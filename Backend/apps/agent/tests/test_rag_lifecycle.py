from copy import deepcopy
from io import StringIO
import importlib
from types import SimpleNamespace
from unittest import skipUnless

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.apps import apps
from django.db import connection, transaction
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.account.models import User
from apps.agent.models import RagDependency, RagExample, RagRevision
from apps.agent.rag_dependencies import capture_dependencies, dependency_issues
from apps.agent.rag_seeds import CATALOG_SOURCE, seed_examples
from apps.agent.rag_services import approve_revision, propose_revision, review_example
from apps.catalog.models import AcademicProgram, Editorial, KnowledgeArea, SharedAcademicProgramKnowledgeArea
from apps.journal.models import Journal, SharedJournalAcademicProgram, SharedJournalPlatform
from apps.platforms.models import Platform, ValidSintaxis
from .test_rag import CONTENT


class LifecycleFixtures(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = User.objects.create_user(email="rag-lifecycle@example.com", permissions={
            "agent": {"rag-examples": {"propose": True, "approve": True}},
        })
        cls.program = AcademicProgram.objects.create(name="Programa ciclo RAG", created_by=cls.author)
        cls.area = KnowledgeArea.objects.create(name="Área ciclo RAG", created_by=cls.author)
        cls.area_link = SharedAcademicProgramKnowledgeArea.objects.create(
            academic_program=cls.program, knowledge_area=cls.area, created_by=cls.author,
        )
        cls.syntax = ValidSintaxis.objects.create(name="Sintaxis RAG", booleans=["AND", "OR"], created_by=cls.author)
        cls.platform = Platform.objects.create(name="Plataforma ciclo RAG", status="publicado",
                                               valid_sintaxis=cls.syntax, created_by=cls.author)
        cls.journal = Journal.objects.create(issn="9999-0003", title="Revista ciclo RAG", active=True,
                                             validated_at=timezone.now(), created_by=cls.author)
        cls.journal_link = SharedJournalAcademicProgram.objects.create(
            journal=cls.journal, academic_program=cls.program, created_by=cls.author,
        )
        cls.platform_link = SharedJournalPlatform.objects.create(
            journal=cls.journal, platform=cls.platform, created_by=cls.author,
        )

    def propose_catalog(self, key="lifecycle-example", dependencies=None):
        return propose_revision(actor=self.author, key=key, content=dict(CONTENT, scope="catalog"),
                                dependencies=dependencies if dependencies is not None else [
                                    {"kind": "journal_program", "object_id": self.journal_link.pk},
                                    {"kind": "journal_platform", "object_id": self.platform_link.pk},
                                    {"kind": "program_area", "object_id": self.area_link.pk},
                                ])

    def approved(self, key="lifecycle-example", dependencies=None):
        return approve_revision(actor=self.author, revision=self.propose_catalog(key, dependencies))


class RagSeedsTests(LifecycleFixtures):
    def setUp(self):
        # Aislar las rutas de la fixture sin borrar físicamente las semillas del catálogo.
        SharedJournalAcademicProgram.objects.exclude(pk=self.journal_link.pk).update(deleted_at=timezone.now())

    def test_startup_command_creates_only_drafts_and_is_idempotent(self):
        output = StringIO()
        call_command("seed_rag_examples", stdout=output)
        self.assertIn("24 borradores creados", output.getvalue())
        self.assertEqual(RagExample.objects.count(), 24)
        self.assertEqual(RagExample.objects.filter(seed_source="concept-map-v1").count(), 20)
        self.assertFalse(RagRevision.objects.exclude(review_status="pending").exists())
        self.assertFalse(RagExample.objects.exclude(status="draft").exists())
        before = list(RagRevision.objects.order_by("pk").values())
        self.assertEqual(seed_examples(), {"created": 0, "skipped": 24})
        self.assertEqual(before, list(RagRevision.objects.order_by("pk").values()))

    def test_seed_depends_on_real_path_including_areas_and_syntax(self):
        seed_examples()
        example = RagExample.objects.get(seed_source=CATALOG_SOURCE)
        revision = example.revisions.get()
        self.assertTrue({"program", "area", "program_area", "journal", "journal_program", "journal_platform",
                         "platform", "syntax"} <= set(revision.dependencies.values_list("kind", flat=True)))
        self.assertEqual(dependency_issues([revision]), {})

    def test_unpublished_dependencies_do_not_prevent_seeding_but_block_approval(self):
        Journal.objects.filter(pk=self.journal.pk).update(active=False, validated_at=None)
        Platform.objects.filter(pk=self.platform.pk).update(status="borrador")
        seed_examples()
        revision = RagExample.objects.get(seed_source=CATALOG_SOURCE).revisions.get()
        with self.assertRaises(ValidationError):
            approve_revision(actor=self.author, revision=revision)
        general = RagExample.objects.get(key="rag-general-clarify-v1").revisions.get()
        self.assertEqual(approve_revision(actor=self.author, revision=general).review_status, "approved")

    def test_human_edit_retirement_and_suspension_survive_repeated_seed(self):
        seed_examples()
        example = RagExample.objects.get(seed_source=CATALOG_SOURCE)
        revision = propose_revision(actor=self.author, example=example, content=dict(CONTENT, guidance="Edición humana."))
        approve_revision(actor=self.author, revision=revision)
        review_example(actor=self.author, example=example, action="retired", reason="Decisión editorial.")
        other = RagExample.objects.get(key="rag-general-clarify-v1")
        review_example(actor=self.author, example=other, action="suspended", reason="Revisión pendiente.")
        before = list(RagExample.objects.order_by("key").values())
        self.assertEqual(seed_examples()["created"], 0)
        self.assertEqual(before, list(RagExample.objects.order_by("key").values()))
        revision.refresh_from_db()
        self.assertEqual(revision.guidance, "Edición humana.")

    def test_renamed_program_does_not_generate_replacement_seed(self):
        seed_examples()
        Program = type(self.program)
        Program.objects.filter(pk=self.program.pk).update(name="Programa renombrado por humano")
        self.assertEqual(seed_examples()["created"], 0)
        self.assertEqual(RagExample.objects.count(), 24)

    def test_no_real_journal_platform_path_means_no_catalog_seed(self):
        SharedJournalPlatform.objects.filter(pk=self.platform_link.pk).update(deleted_at=timezone.now())
        self.assertEqual(seed_examples()["created"], 23)
        self.assertFalse(RagExample.objects.filter(seed_source=CATALOG_SOURCE).exists())

    def test_source_keys_do_not_depend_on_local_ids(self):
        old = capture_dependencies([{"kind": "journal_program", "object_id": self.journal_link.pk}])
        original_id = self.journal_link.pk
        self.journal_link.delete()
        replacement = SharedJournalAcademicProgram.objects.create(
            journal=self.journal, academic_program=self.program, created_by=self.author,
        )
        new = capture_dependencies([{"kind": "journal_program", "object_id": replacement.pk}])
        self.assertNotEqual(original_id, replacement.pk)
        self.assertEqual({(row["kind"], row["source_key"]) for row in old},
                         {(row["kind"], row["source_key"]) for row in new})


class RagDependencyGuardTests(LifecycleFixtures):
    def test_reapplying_legacy_guard_preserves_approvals_with_snapshots(self):
        revision = self.approved()
        migration = importlib.import_module("apps.agent.migrations.0006_rag_catalog_invalidation")
        migration.suspend_legacy(apps, SimpleNamespace(connection=connection))
        revision.example.refresh_from_db()
        self.assertEqual(revision.example.status, "approved")
        self.assertFalse(revision.example.review_events.filter(action="suspended").exists())

    def test_missing_dependency_stays_pending_and_is_never_approved(self):
        revision = self.propose_catalog(dependencies=[{
            "kind": "journal", "object_id": None, "source_key": "journal:not-imported-yet",
        }])
        self.assertEqual(revision.review_status, "pending")
        self.assertIn(revision.pk, dependency_issues([revision]))
        with self.assertRaises(ValidationError):
            approve_revision(actor=self.author, revision=revision)

    def test_guard_rejects_changed_content_even_without_invalidation_event(self):
        # Un borrador no se suspende automáticamente: aún espera aprobación.
        revision = self.propose_catalog()
        Journal.objects.filter(pk=self.journal.pk).update(title="Título nuevo")
        revision.example.refresh_from_db()
        self.assertEqual(revision.example.status, "draft")
        self.assertIn(revision.pk, dependency_issues([revision]))
        with self.assertRaises(ValidationError):
            approve_revision(actor=self.author, revision=revision)

    def test_guard_batches_one_hundred_revisions_without_per_example_queries(self):
        references = capture_dependencies([{"kind": "journal_program", "object_id": self.journal_link.pk}])
        examples = RagExample.objects.bulk_create([RagExample(key=f"batch-{i}") for i in range(100)])
        revisions = [RagRevision(example=example, number=1, **dict(deepcopy(CONTENT), scope="catalog")) for example in examples]
        for revision in revisions:
            revision.content_hash = revision.calculate_hash()
        RagRevision.objects.bulk_create(revisions)
        RagDependency.objects.bulk_create([RagDependency(revision=revision, **row)
                                           for revision in revisions for row in references])
        with CaptureQueriesContext(connection) as single:
            self.assertEqual(dependency_issues(revisions[:1]), {})
        with CaptureQueriesContext(connection) as hundred:
            self.assertEqual(dependency_issues(revisions), {})
        self.assertEqual(len(single), len(hundred))
        self.assertLessEqual(len(hundred), 5)  # Dependencias + tres tipos de catálogo.

    def test_review_requires_approval_permission_and_preserves_history(self):
        revision = self.approved()
        self.author.permissions = {"agent": {"rag-examples": {"propose": True}}}
        with self.assertRaises(PermissionDenied):
            review_example(actor=self.author, example=revision.example, action="retired", reason="Revisión.")


@skipUnless(connection.vendor == "postgresql", "La invalidación transaccional se implementa en PostgreSQL.")
class RagCatalogInvalidationTests(LifecycleFixtures):
    def test_bulk_update_suspends_only_dependent_active_examples(self):
        revision = self.approved()
        general = propose_revision(actor=self.author, key="independent", content=CONTENT)
        approve_revision(actor=self.author, revision=general)
        independent = self.approved("independent-catalog", [{"kind": "program", "object_id": self.program.pk}])
        Journal.objects.filter(pk=self.journal.pk).update(title="Título corregido")
        revision.example.refresh_from_db()
        general.example.refresh_from_db()
        independent.example.refresh_from_db()
        self.assertEqual(revision.example.status, "suspended")
        self.assertEqual(general.example.status, "approved")
        self.assertEqual(independent.example.status, "approved")
        revision.refresh_from_db()
        self.assertEqual(revision.review_status, "approved")  # Conservar historia, no reescribirla.
        event = revision.example.review_events.get(action="suspended")
        self.assertIsNone(event.actor_id)
        self.assertIn("journal:", event.reason)

    def test_raw_sql_and_related_endpoint_changes_are_observed(self):
        revision = self.approved()
        with connection.cursor() as cursor:
            cursor.execute("UPDATE catalog_knowledgearea SET name = %s WHERE id = %s", ["Área corregida", self.area.pk])
        revision.example.refresh_from_db()
        self.assertEqual(revision.example.status, "suspended")

    def test_audit_only_or_identical_updates_do_not_suspend(self):
        revision = self.approved()
        Journal.objects.filter(pk=self.journal.pk).update(updated_at=timezone.now(), title=self.journal.title)
        revision.example.refresh_from_db()
        self.assertEqual(revision.example.status, "approved")
        self.assertFalse(revision.example.review_events.filter(action="suspended").exists())

    def test_journal_origin_date_change_invalidates_its_examples(self):
        revision = self.approved()
        Journal.objects.filter(pk=self.journal.pk).update(publication_date="2020-01-01")
        revision.example.refresh_from_db()
        self.assertEqual(revision.example.status, "suspended")
        self.assertIn(revision.pk, dependency_issues([revision]))

    def test_reassigned_editorial_invalidates_journal_dependencies(self):
        revision = self.approved()
        editorial = Editorial.objects.create(name="Editorial nueva RAG", created_by=self.author)
        Journal.objects.filter(pk=self.journal.pk).update(editorial=editorial)
        revision.example.refresh_from_db()
        self.assertEqual(revision.example.status, "suspended")
        self.assertIn(revision.pk, dependency_issues([revision]))

    def test_relation_soft_delete_and_restore_never_auto_reactivate(self):
        revision = self.approved()
        self.journal_link.soft_delete(self.author, "Relación incorrecta.")
        revision.example.refresh_from_db()
        self.assertEqual(revision.example.status, "suspended")
        self.journal_link.restore()
        revision.example.refresh_from_db()
        self.assertEqual(revision.example.status, "suspended")
        self.assertEqual(revision.example.review_events.filter(action="suspended").count(), 1)

    def test_physical_relation_delete_preserves_example_and_history(self):
        revision = self.approved()
        target_id = self.platform_link.pk
        self.platform_link.delete()
        revision.example.refresh_from_db()
        self.assertEqual(revision.example.status, "suspended")
        self.assertTrue(revision.dependencies.filter(kind="journal_platform", object_id=target_id).exists())
        with self.assertRaises(ValidationError):
            review_example(actor=self.author, example=revision.example, action="confirmed", reason="Revisado.")

    def test_catalog_rollback_also_rolls_back_suspension(self):
        revision = self.approved()
        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                Journal.objects.filter(pk=self.journal.pk).update(active=False)
                raise RuntimeError("Cancelar la operación de catálogo")
        revision.example.refresh_from_db()
        self.assertEqual(revision.example.status, "approved")
        self.assertFalse(revision.example.review_events.filter(action="suspended").exists())

    def test_human_confirmation_creates_new_revision_after_catalog_change(self):
        revision = self.approved()
        old_hashes = list(revision.dependencies.order_by("pk").values_list("source_hash", flat=True))
        Journal.objects.filter(pk=self.journal.pk).update(title="Título actualizado")
        confirmed = review_example(actor=self.author, example=revision.example, action="confirmed", reason="La guía sigue siendo válida.")
        revision.example.refresh_from_db()
        self.assertEqual(revision.example.status, "approved")
        self.assertNotEqual(confirmed.pk, revision.pk)
        self.assertEqual(confirmed.number, 2)
        self.assertEqual(old_hashes, list(revision.dependencies.order_by("pk").values_list("source_hash", flat=True)))
        self.assertEqual(dependency_issues([confirmed]), {})
        self.assertTrue(confirmed.review_events.filter(action="confirmed", actor=self.author).exists())

    def test_unpublished_dependency_cannot_be_confirmed_and_retired_stays_retired(self):
        revision = self.approved()
        Platform.objects.filter(pk=self.platform.pk).update(status="borrador")
        with self.assertRaises(ValidationError):
            review_example(actor=self.author, example=revision.example, action="confirmed", reason="Revisado.")
        self.assertEqual(revision.example.revisions.count(), 1)  # La operación fallida es atómica.
        review_example(actor=self.author, example=revision.example, action="retired", reason="Sin respaldo actual.")
        Platform.objects.filter(pk=self.platform.pk).update(status="publicado")
        revision.example.refresh_from_db()
        self.assertEqual(revision.example.status, "retired")
        with self.assertRaises(ValidationError):
            review_example(actor=self.author, example=revision.example, action="confirmed", reason="Reactivar.")

    def test_pending_replacement_does_not_invalidate_valid_active_revision(self):
        revision = self.approved(dependencies=[{"kind": "program", "object_id": self.program.pk}])
        pending = propose_revision(actor=self.author, example=revision.example, content=dict(CONTENT, scope="catalog"),
                                   dependencies=[{"kind": "journal", "object_id": self.journal.pk}])
        Journal.objects.filter(pk=self.journal.pk).update(title="Título distinto")
        revision.example.refresh_from_db()
        self.assertEqual(revision.example.status, "approved")
        self.assertEqual(dependency_issues([revision]), {})
        self.assertIn(pending.pk, dependency_issues([pending]))
