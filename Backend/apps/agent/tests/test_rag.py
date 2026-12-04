from copy import deepcopy

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.utils import timezone
from pgvector.django import CosineDistance

from apps.account.models import User
from apps.account.permissions import normalize_permissions
from apps.agent.models import RagDependency, RagEmbedding, RagExample, RagRevision
from apps.agent.rag_permissions import RagExamplePermission
from apps.agent.rag_services import approve_revision, propose_revision
from apps.catalog.models import AcademicProgram
from apps.journal.models import Journal, SharedJournalAcademicProgram
from apps.platforms.models import Platform


CONTENT = {
    "stage": "clarification", "scope": "general", "language": "es",
    "user_message": "Quiero investigar modelos.", "context": {},
    "expected_response": {"pregunta": "¿Qué tipo de modelos y para qué aplicación?"},
    "guidance": "Preguntar por el objeto y propósito antes de recomendar plataformas.",
}


class RagPermissionTests(SimpleTestCase):
    def test_propose_does_not_grant_approve_and_actions_are_separate(self):
        from types import SimpleNamespace

        permissions = normalize_permissions({"agent": {"rag-examples": {"propose": True}}})
        self.assertTrue(permissions["agent"]["rag-examples"]["view"])
        user = SimpleNamespace(is_authenticated=True, is_superadmin=False,
                               force_password_change=False, effective_permissions=lambda: permissions)
        factory, permission = RequestFactory(), RagExamplePermission()
        for method, path, expected in [
            ("GET", "/api/agent/rag-examples/", True),
            ("POST", "/api/agent/rag-examples/", True),
            ("PATCH", "/api/agent/rag-examples/1/", True),
            ("POST", "/api/agent/rag-examples/1/approve/", False),
            ("POST", "/api/agent/rag-examples/1/retire/", False),
        ]:
            with self.subTest(method=method, path=path):
                request = factory.generic(method, path)
                request.user = user
                self.assertEqual(permission.has_permission(request, None), expected)
        permissions["agent"]["rag-examples"]["approve"] = True
        request = factory.post("/api/agent/rag-examples/1/approve/")
        request.user = user
        self.assertTrue(permission.has_permission(request, None))


class RagWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.proposer = User.objects.create_user(
            email="rag-proposer@example.com", permissions={"agent": {"rag-examples": {"propose": True}}},
        )
        cls.approver = User.objects.create_user(
            email="rag-approver@example.com", permissions={"agent": {"rag-examples": {"approve": True}}},
        )
        cls.program = AcademicProgram.objects.create(name="Programa de prueba RAG", created_by=cls.proposer)
        cls.journal = Journal.objects.create(issn="9999-0001", title="Revista de prueba RAG", created_by=cls.proposer)
        cls.link = SharedJournalAcademicProgram.objects.create(
            journal=cls.journal, academic_program=cls.program, created_by=cls.proposer,
        )

    def propose(self, key="test-example", **changes):
        content = deepcopy(CONTENT)
        content.update(changes)
        return propose_revision(actor=self.proposer, key=key, content=content)

    def catalog_revision(self, kind="journal_program", target=None):
        content = dict(CONTENT, scope="catalog")
        return propose_revision(actor=self.proposer, key="catalog-example", content=content, dependencies=[{
            "kind": kind, "object_id": (target or self.link).pk, "source_key": "test-catalog-source",
        }])

    def publish_journal(self):
        self.journal.active = True
        self.journal.validated_by = self.approver
        self.journal.validated_at = timezone.now()
        self.journal.save()

    def test_proposal_is_pending_and_cannot_self_approve_without_permission(self):
        revision = self.propose()
        self.assertEqual(revision.example.status, "draft")
        self.assertIsNone(revision.example.active_revision_id)
        self.assertEqual(revision.review_status, "pending")
        with self.assertRaises(PermissionDenied):
            propose_revision(actor=self.approver, key="approve-only", content=CONTENT)
        with self.assertRaises(PermissionDenied):
            approve_revision(actor=self.proposer, revision=revision)
        revision.refresh_from_db()
        self.assertIsNone(revision.approved_at)
        self.assertEqual(revision.example.review_events.count(), 1)

    def test_general_example_can_be_approved_without_published_journals(self):
        revision = approve_revision(actor=self.approver, revision=self.propose())
        revision.example.refresh_from_db()
        self.assertEqual(revision.example.active_revision_id, revision.pk)
        self.assertEqual(revision.example.status, "approved")
        self.assertEqual(revision.approved_by, self.approver)
        self.assertIsNotNone(revision.approved_at)
        self.assertEqual(list(revision.example.review_events.order_by("pk").values_list("action", flat=True)), ["proposed", "approved"])

    def test_same_person_can_propose_and_approve_with_both_permissions(self):
        self.proposer.permissions["agent"]["rag-examples"]["approve"] = True
        self.proposer.save(update_fields=["permissions"])
        revision = approve_revision(actor=self.proposer, revision=self.propose())
        self.assertEqual(revision.proposed_by_id, revision.approved_by_id)

    def test_unpublished_relation_blocks_approval_and_publication_does_not_approve(self):
        revision = self.catalog_revision()
        with self.assertRaises(ValidationError):
            approve_revision(actor=self.approver, revision=revision)
        self.publish_journal()
        revision.refresh_from_db()
        self.assertEqual(revision.review_status, "pending")
        self.assertIsNone(revision.example.active_revision_id)
        self.assertEqual(approve_revision(actor=self.approver, revision=revision).review_status, "approved")

    def test_draft_platform_blocks_approval(self):
        platform = Platform.objects.create(name="Plataforma RAG", created_by=self.proposer)
        revision = self.catalog_revision(kind="platform", target=platform)
        with self.assertRaises(ValidationError):
            approve_revision(actor=self.approver, revision=revision)
        platform.status = "publicado"
        platform.save()
        self.assertEqual(approve_revision(actor=self.approver, revision=revision).review_status, "approved")

    def test_deleted_endpoint_cannot_be_approved_through_a_live_relation(self):
        self.publish_journal()
        revision = self.catalog_revision()
        self.program.soft_delete(self.approver, "Prueba de borrado lógico")
        with self.assertRaises(ValidationError):
            approve_revision(actor=self.approver, revision=revision)

    def test_missing_and_soft_deleted_dependency_block_approval(self):
        revision = self.catalog_revision()
        self.link.soft_delete(self.approver, "Prueba de relación eliminada")
        with self.assertRaises(ValidationError):
            approve_revision(actor=self.approver, revision=revision)
        self.link.delete()
        with self.assertRaises(ValidationError):
            approve_revision(actor=self.approver, revision=revision)

    def test_catalog_example_requires_dependencies_and_general_rejects_them(self):
        revision = self.propose(scope="catalog")
        with self.assertRaises(ValidationError):
            approve_revision(actor=self.approver, revision=revision)
        with self.assertRaises(ValidationError):
            propose_revision(actor=self.proposer, key="invalid-general", content=CONTENT, dependencies=[{
                "kind": "journal", "object_id": self.journal.pk, "source_key": "issn:9999-0001",
            }])
        self.assertFalse(RagExample.objects.filter(key="invalid-general").exists())

    def test_new_proposal_keeps_previous_approved_revision_until_review(self):
        first = approve_revision(actor=self.approver, revision=self.propose())
        second = propose_revision(actor=self.proposer, example=first.example,
                                  content=dict(CONTENT, guidance="Una guía corregida."))
        first.example.refresh_from_db()
        self.assertEqual(first.example.active_revision_id, first.pk)
        self.assertEqual(second.number, 2)
        self.assertNotEqual(first.content_hash, second.content_hash)
        approve_revision(actor=self.approver, revision=second)
        first.refresh_from_db()
        self.assertEqual(first.review_status, "approved")
        with self.assertRaises(ValidationError):
            approve_revision(actor=self.approver, revision=first)

    def test_approved_content_and_dependencies_cannot_be_edited(self):
        self.publish_journal()
        revision = self.catalog_revision()
        dependency = revision.dependencies.get(kind="journal_program")  # Instancia anterior a la aprobación.
        approve_revision(actor=self.approver, revision=revision)
        revision.guidance = "Cambio sin revisión"
        with self.assertRaises(ValidationError):
            revision.save()
        dependency.source_key = "Cambio sin revisión"
        with self.assertRaises(ValidationError):
            dependency.save()
        with self.assertRaises(ValidationError):
            dependency.delete()
        dependency.revision = self.propose(key="other-example")
        with self.assertRaises(ValidationError):
            dependency.save()
        event = revision.example.review_events.first()
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()

    def test_cannot_forge_approval_fields_or_use_inactive_actor(self):
        with self.assertRaises(ValidationError):
            self.propose(review_status="approved")
        self.assertFalse(RagExample.objects.filter(key="test-example").exists())
        pending = self.propose()
        with self.assertRaises(ValidationError):
            RagRevision.objects.create(example=pending.example, number=2, proposed_by=self.proposer,
                                       review_status="approved", approved_by=self.approver,
                                       approved_at=timezone.now(), **CONTENT)
        self.approver.is_active = False
        with self.assertRaises(PermissionDenied):
            approve_revision(actor=self.approver, revision=pending)

    def test_database_rejects_approval_without_audit_metadata(self):
        revision = self.propose()
        with self.assertRaises(IntegrityError), transaction.atomic():
            RagRevision.objects.filter(pk=revision.pk).update(review_status="approved")
        with self.assertRaises(IntegrityError), transaction.atomic():
            RagExample.objects.filter(pk=revision.example_id).update(status="approved")

    def test_embedding_matches_content_model_revision_and_dimensions(self):
        revision = self.propose()
        vector = [1.0] + [0.0] * 383
        embedding = RagEmbedding.objects.create(revision=revision, model_revision="fixture-model-revision",
                                                input_hash=revision.content_hash, vector=vector)
        embedding.refresh_from_db()
        self.assertEqual(len(embedding.vector), 384)
        for values in ({"vector": [1.0, 0.0]}, {"input_hash": "a" * 64}, {"vector": [float("nan")] * 384}):
            with self.subTest(values=list(values)), self.assertRaises(ValidationError):
                fields = {"input_hash": revision.content_hash, "vector": vector, **values}
                RagEmbedding.objects.create(revision=revision, model_revision="invalid-fixture",
                                            **fields)
        if connection.vendor == "postgresql":
            distance = RagEmbedding.objects.annotate(distance=CosineDistance("vector", vector)).get(pk=embedding.pk).distance
            self.assertAlmostEqual(distance, 0.0)
            with self.assertRaises(DatabaseError), transaction.atomic():
                # Saltar validación Python para comprobar vector(384) en PostgreSQL.
                RagEmbedding.objects.filter(pk=embedding.pk).update(vector=[1.0, 0.0])
