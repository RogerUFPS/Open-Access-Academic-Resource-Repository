import math
from unittest.mock import patch

from django.db import connection
from django.test import SimpleTestCase, TestCase, override_settings
from django.test.utils import CaptureQueriesContext

from apps.account.models import User
from apps.agent.rag_models import RagEmbedding, RagExample, RagRevision
from apps.agent.rag_retrieval import (
    MODEL, MODEL_REVISION, MODEL_ID, encode, eligible_embeddings, index_revision, pending_revisions, retrieve_examples,
)
from apps.agent.rag_services import approve_revision, propose_revision
from .test_rag import CONTENT


def vector(cosine=1):
    return [cosine, math.sqrt(1-cosine*cosine)] + [0.0]*382


@override_settings(RAG_ENABLED=True, RAG_MIN_SIMILARITY=0.8, RAG_MAX_SIMILARITY_GAP=0.01)
class RetrievalTests(TestCase):
    def setUp(self):
        if connection.vendor != "postgresql":
            self.skipTest("La recuperación vectorial se valida en PostgreSQL real.")

    @classmethod
    def setUpTestData(cls):
        cls.actor = User.objects.create_user(email="rag-retrieval@example.com", permissions={
            "agent": {"rag-examples": {"view": True, "propose": True, "approve": True}}})

    def example(self, key, *, similarity=1, status="approved", stage="clarification", **changes):
        revision = propose_revision(actor=self.actor, key=key, content={**CONTENT, "stage": stage, **changes})
        if status != "draft":
            approve_revision(actor=self.actor, revision=revision)
            revision.refresh_from_db()
        if status in {"suspended", "retired"}:
            RagExample.objects.filter(pk=revision.example_id).update(status=status)
        RagEmbedding.objects.create(revision=revision, model_name=MODEL, model_revision=MODEL_REVISION,
                                     input_hash=revision.content_hash, vector=vector(similarity))
        return revision

    def search(self):
        with patch("apps.agent.rag_retrieval.encode", return_value=[vector()]):
            return retrieve_examples("Consulta suficientemente clara", stage="clarification")

    def test_only_current_approved_active_matching_embeddings_are_eligible(self):
        valid = self.example("valid")
        for status in ("draft", "suspended", "retired"):
            self.example(status, status=status)
        wrong_model = self.example("wrong-model")
        RagEmbedding.objects.filter(revision=wrong_model).update(model_revision="obsolete")
        stale = self.example("stale")
        RagEmbedding.objects.filter(revision=stale).update(input_hash="f"*64)
        self.example("other-stage", stage="recommendation")
        self.assertEqual([r["revision_id"] for r in self.search()], [valid.pk])

    def test_all_stages_share_the_encoder_but_rank_independently(self):
        clarification = self.example("clarify", similarity=0.99)
        recommend = self.example("recommend", stage="recommendation", similarity=0.86)
        abstain = self.example("abstain", stage="abstention", similarity=0.84)
        self.example("weak-recommend", stage="recommendation", similarity=0.83, guidance="Guía secundaria.")
        with patch("apps.agent.rag_retrieval.encode", return_value=[vector()]) as encoder:
            results = retrieve_examples("Consulta suficientemente clara", stage=None)
        encoder.assert_called_once_with(["Consulta suficientemente clara"], "query")
        self.assertEqual([row["revision_id"] for row in results], [clarification.pk, recommend.pk, abstain.pk])

    def test_inactive_historical_revision_cannot_replace_current_proposal(self):
        old = self.example("history")
        new = propose_revision(actor=self.actor, example=old.example, content={**CONTENT, "guidance": "Guía nueva"})
        self.assertEqual([r["revision_id"] for r in self.search()], [old.pk])
        approve_revision(actor=self.actor, revision=new)
        self.assertEqual(self.search(), [])
        self.assertIn(new.pk, list(pending_revisions()))

    def test_raw_content_tampering_invalidates_embedding(self):
        revision = self.example("tampered")
        RagRevision.objects.filter(pk=revision.pk).update(guidance="Contenido cambiado sin revisión")
        self.assertEqual(self.search(), [])

    def test_empty_repository_does_not_call_encoder(self):
        with patch("apps.agent.rag_retrieval.encode") as encoder:
            self.assertEqual(retrieve_examples("Consulta clara"), [])
            encoder.assert_not_called()

    def test_encoder_failure_continues_without_rag(self):
        self.example("outage")
        with patch("apps.agent.rag_retrieval.encode", side_effect=TimeoutError):
            self.assertEqual(retrieve_examples("Consulta clara"), [])

    def test_retrieval_rechecks_approval_if_retired_during_dependency_check(self):
        revision = self.example("retired-during-check")
        def retire(_):
            RagExample.objects.filter(pk=revision.example_id).update(status="retired")
            return {}
        with patch("apps.agent.rag_retrieval.dependency_issues", side_effect=retire):
            self.assertEqual(self.search(), [])

    def test_disabled_retrieval_performs_no_queries(self):
        with override_settings(RAG_ENABLED=False), self.assertNumQueries(0):
            self.assertEqual(retrieve_examples("Consulta clara"), [])

    def test_rank_threshold_dedup_and_maximum_three(self):
        if connection.vendor != "postgresql":
            self.skipTest("CosineDistance requiere PostgreSQL con pgvector")
        expected = []
        for n, similarity in enumerate([0.95, 0.949, 0.945, 0.85, 0.79]):
            row = self.example(f"rank-{n}", similarity=similarity, guidance=f"Guía diferente {n}")
            if n < 3:
                expected.append(row.pk)
        self.example("copy", similarity=0.949, guidance="Guía diferente 1")
        self.assertEqual([r["revision_id"] for r in self.search()], expected)

    def test_large_example_is_not_truncated_to_fit_context(self):
        self.example("too-large", guidance="Conservar esta condición. "*1000)
        self.assertEqual(self.search(), [])

    def test_index_is_idempotent_and_ignores_unapproved_or_inactive_versions(self):
        pending = propose_revision(actor=self.actor, key="index", content=CONTENT)
        with patch("apps.agent.rag_retrieval.encode", return_value=[vector()]) as encoder:
            self.assertFalse(index_revision(pending.pk))
            encoder.assert_not_called()
            approve_revision(actor=self.actor, revision=pending)
            self.assertTrue(index_revision(pending.pk))
            self.assertFalse(index_revision(pending.pk))
            encoder.assert_called_once()
        self.assertEqual(eligible_embeddings().count(), 1)

    def test_index_rechecks_status_after_remote_encoding(self):
        revision = propose_revision(actor=self.actor, key="race", content=CONTENT)
        approve_revision(actor=self.actor, revision=revision)
        def retire(*args, **kwargs):
            RagExample.objects.filter(pk=revision.example_id).update(status="retired")
            return [vector()]
        with patch("apps.agent.rag_retrieval.encode", side_effect=retire):
            self.assertFalse(index_revision(revision.pk))
        self.assertFalse(RagEmbedding.objects.exists())

    def test_retrieval_query_count_is_bounded_at_100_and_1000_examples(self):
        if connection.vendor != "postgresql":
            self.skipTest("Requiere pgvector")
        self.example("single")
        with CaptureQueriesContext(connection) as first:
            self.search()
        count = 1
        for size in (100, 1000):
            with self.subTest(examples=size):
                for n in range(count, size):
                    self.example(f"scale-{n}", guidance=f"Guía {n}")
                count = size
                self.assertEqual(eligible_embeddings().count(), size)
                with CaptureQueriesContext(connection) as many:
                    results = self.search()
                self.assertEqual(len(first), len(many))
                self.assertLessEqual(len(many), 5)
                self.assertLessEqual(len(results), 3)

    def test_missing_dependency_blocks_retrieval_even_without_trigger(self):
        from apps.agent.rag_models import RagDependency
        revision = self.example("missing")
        # Simular datos inconsistentes/importados sin pasar por los servicios.
        RagDependency.objects.bulk_create([RagDependency(revision=revision, kind="program", object_id=None,
                                                        source_key="program:missing")])
        self.assertEqual(self.search(), [])


class EncoderContractTests(SimpleTestCase):
    @override_settings(RAG_ENABLED=True)
    def test_reconciliation_advances_past_failed_first_batch(self):
        from apps.agent.rag_tasks import reconcile_rag
        with patch("apps.agent.rag_tasks.pending_revisions", return_value=list(range(1, 33))), \
                patch("apps.agent.rag_tasks.index_rag_revision") as index, \
                patch.object(reconcile_rag, "apply_async") as continuation:
            reconcile_rag()
            self.assertEqual(index.call_count, 32)
            continuation.assert_called_once_with(kwargs={"after_id": 32}, retry=False)

    def test_remote_model_dimension_normalization_and_finite_values_are_checked(self):
        for changes in ({"model_id": "different"}, {"dimensions": 768}, {"vectors": []},
                        {"vectors": [[float("nan")]*384]}, {"vectors": [[0.0]*384]}):
            with self.subTest(changes=changes), patch("apps.agent.rag_retrieval.httpx.Client") as client:
                client.return_value.__enter__.return_value.post.return_value.json.return_value = {
                    "model_id": MODEL_ID, "dimensions": 384, "vectors": [vector()], **changes}
                with self.assertRaises(ValueError):
                    encode(["Consulta"], "query")

    def test_remote_encoder_never_receives_visitor_credentials(self):
        with override_settings(AGENT_SERVICE_API_KEY="service-only"), patch("apps.agent.rag_retrieval.httpx.Client") as client:
            remote = client.return_value.__enter__.return_value
            remote.post.return_value.json.return_value = {"model_id": MODEL_ID, "dimensions": 384, "vectors": [vector()]}
            encode(["Consulta"], "query")
            self.assertEqual(remote.post.call_args.kwargs["headers"], {"X-API-Key": "service-only"})
