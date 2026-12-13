import json
from io import StringIO
from unittest.mock import MagicMock, patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from apps.account.models import User
from apps.agent.delivery import CORPUS, load_delivery
from apps.agent.rag_dependencies import dependency_issues
from apps.agent.rag_models import RagExample, RagRevision
from apps.agent.rag_retrieval import MODEL_ID
from apps.agent.rag_seeds import create_seed
from apps.agent.rag_services import propose_revision, review_example
from apps.catalog.models import AcademicProgram


class DeliveryCorpusTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.actor = User.objects.create_user(email="delivery-reviewer@example.com", permissions={
            "agent": {"rag-examples": {"propose": True, "approve": True}}})
        cls.corpus = json.loads(CORPUS.read_text())["examples"]

    def test_fresh_delivery_is_approved_traceable_and_has_valid_dependencies(self):
        permissions = User.objects.get(code=0).permissions
        result = load_delivery()
        self.assertEqual(result["approved"], 71)
        self.assertEqual(result["unavailable"], [])
        self.assertEqual(RagExample.objects.filter(status="approved").count(), 71)
        revisions = list(RagRevision.objects.all())
        self.assertEqual(dependency_issues(revisions), {})
        self.assertEqual(sum(revision.scope == "catalog" for revision in revisions), 52)
        for revision in revisions:
            self.assertEqual(revision.calculate_hash(), revision.content_hash)
            self.assertEqual(revision.approved_by.code, 0)
            self.assertTrue(revision.example.review_events.filter(action="approved", reason__contains="expresamente autorizada").exists())
        self.assertEqual(User.objects.get(code=0).permissions, permissions)

    def test_restart_preserves_every_revision_event_and_approval(self):
        load_delivery()
        before = list(RagRevision.objects.order_by("pk").values())
        events = sum(example.review_events.count() for example in RagExample.objects.all())
        result = load_delivery()
        self.assertEqual((result["approved"], result["preserved"]), (0, 71))
        self.assertEqual(before, list(RagRevision.objects.order_by("pk").values()))
        self.assertEqual(events, sum(example.review_events.count() for example in RagExample.objects.all()))

    def test_pristine_old_seed_is_promoted_but_future_proposal_is_not(self):
        row = self.corpus[0]
        create_seed(key=row["key"], source=row["source"], content=row["content"])
        future = propose_revision(actor=self.actor, key="future-human-proposal", content=row["content"])
        self.assertEqual(load_delivery()["approved"], 71)
        future.refresh_from_db()
        self.assertEqual(future.review_status, "pending")
        self.assertEqual(future.example.status, "draft")

    def test_human_edit_and_suspension_are_never_overwritten(self):
        row = self.corpus[0]
        create_seed(key=row["key"], source=row["source"], content=row["content"])
        example = RagExample.objects.get(key=row["key"])
        edited = propose_revision(actor=self.actor, example=example,
                                  content={**row["content"], "guidance": "Edición del administrador."})
        result = load_delivery()
        self.assertEqual(result["approved"], 70)
        edited.refresh_from_db()
        self.assertEqual(edited.review_status, "pending")
        approved = RagExample.objects.filter(status="approved").first()
        review_example(actor=self.actor, example=approved, action="suspended", reason="Revisión necesaria.")
        load_delivery()
        approved.refresh_from_db()
        self.assertEqual(approved.status, "suspended")

    def test_retired_and_changed_catalog_remain_subject_to_human_review(self):
        load_delivery()
        general = RagExample.objects.get(key=self.corpus[0]["key"])
        review_example(actor=self.actor, example=general, action="retired", reason="Retirada humana.")
        row = next(row for row in self.corpus if row.get("references"))
        program = AcademicProgram.objects.get(name=row["references"]["program"])
        program.name += " actualizado"
        program.save(update_fields=["name"])
        catalog = RagExample.objects.get(key=row["key"])
        self.assertEqual(catalog.status, "suspended")
        self.assertEqual(load_delivery()["approved"], 0)
        general.refresh_from_db()
        catalog.refresh_from_db()
        self.assertEqual((general.status, catalog.status), ("retired", "suspended"))

    def test_missing_reference_does_not_leave_a_partially_approved_example(self):
        row = next(row for row in self.corpus if row.get("references"))
        program = AcademicProgram.objects.get(name=row["references"]["program"])
        AcademicProgram.objects.filter(pk=program.pk).update(name="Nombre cambiado antes de importar")
        result = load_delivery()
        self.assertTrue(any(key == row["key"] for key, _ in result["unavailable"]))
        self.assertFalse(RagExample.objects.filter(key=row["key"]).exists())

    @override_settings(RAG_ENABLED=True, AGENT_SERVICE_API_KEY="encoder-test")
    def test_startup_waits_for_matching_encoder_and_indexes_approved_corpus(self):
        response = MagicMock()
        response.json.return_value = {"ready": True, "model_id": MODEL_ID}
        with patch("apps.agent.management.commands.prepare_delivery_rag.httpx.Client") as client, \
                patch("apps.agent.management.commands.prepare_delivery_rag.index_revision", return_value=True) as index:
            client.return_value.__enter__.return_value.get.return_value = response
            call_command("prepare_delivery_rag", stdout=StringIO())
        self.assertEqual(index.call_count, 71)

    @override_settings(RAG_ENABLED=True, AGENT_SERVICE_API_KEY="encoder-test")
    def test_unready_encoder_fails_startup_without_duplicating_imported_data(self):
        response = MagicMock()
        response.json.return_value = {"ready": False, "model_id": MODEL_ID}
        with patch("apps.agent.management.commands.prepare_delivery_rag.httpx.Client") as client:
            client.return_value.__enter__.return_value.get.return_value = response
            with self.assertRaisesMessage(CommandError, "E5 no está preparado"):
                call_command("prepare_delivery_rag", timeout=0, stdout=StringIO())
        self.assertEqual(load_delivery()["preserved"], 71)
