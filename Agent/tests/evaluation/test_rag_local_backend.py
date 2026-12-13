"""Run explicitly in the Backend image, with no network or DB."""
import contextlib
import os
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from rag_local_producer import Degraded, compose_ip, prepare, select
from rag_pipe import SAMPLE


@unittest.skipUnless(os.getenv('RAG_BACKEND_TESTS') == '1', 'requires isolated Backend test image')
class BackendRetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import django
        django.setup()
        from apps.agent import rag_retrieval
        cls.retrieval = rag_retrieval

    def test_real_retrieval_has_distinguishable_successful_nonempty_and_empty(self):
        module = self.retrieval
        revision = SimpleNamespace(pk=7721, example_id='private-fixture', language='es', stage='clarification',
            scope='general', user_message='private test text', context={}, expected_response={}, guidance='fixture',
            content_hash='known', calculate_hash=lambda: 'known')
        row = SimpleNamespace(revision=revision, distance=.1, revision_id=revision.pk, input_hash='known')
        queryset = MagicMock()
        queryset.exists.side_effect = [True, False, False, False, False]
        candidates = queryset.annotate.return_value.filter.return_value.order_by.return_value.select_related.return_value
        candidates.prefetch_related.return_value.__getitem__.return_value = [row]
        current = MagicMock()
        current.filter.return_value.values_list.return_value = [(revision.pk, 'known')]
        with (patch.object(module, 'eligible_embeddings', return_value=queryset),
              patch.object(module, 'encode', return_value=[[1]]) as encoder,
              patch.object(module, 'dependency_issues', return_value={}),
              patch.object(module, 'RagRevision', SimpleNamespace(Stage=module.RagRevision.Stage, objects=current))):
            result = select(module, {case: 'Consulta sintética' for case in SAMPLE})
        self.assertEqual(result[SAMPLE[0]][0]['revision_id'], revision.pk)
        self.assertTrue(all(result[case] == [] for case in SAMPLE[1:]))
        encoder.assert_called_once_with(['Consulta sintética'], 'query')

    def test_real_retrieval_warning_is_fail_closed_for_database_and_encoder(self):
        module = self.retrieval
        for boundary in ('eligible_embeddings', 'encode'):
            with patch.object(module, 'eligible_embeddings', return_value=MagicMock()):
                with patch.object(module, boundary, side_effect=RuntimeError('PRIVATE_SENTINEL')):
                    with self.assertRaises(Degraded):
                        select(module, {case: 'Consulta sintética' for case in SAMPLE})

    def test_second_snapshot_failure_drops_entire_selection(self):
        observed = []

        @contextlib.contextmanager
        def verify():
            observed.append(1)
            if len(observed) == 2:
                raise ValueError('fixture drift')
            yield

        fake = SimpleNamespace(logger=object(), retrieve_examples=lambda *a, **k: [])
        with self.assertRaises(ValueError):
            prepare({case: 'Consulta sintética' for case in SAMPLE}, verify, fake)
        self.assertEqual(observed, [1, 1])

    def test_rejects_non_private_addresses(self):
        for address in ('localhost', '127.0.0.1', '8.8.8.8', '169.254.169.254', '::1'):
            with self.assertRaises(ValueError):
                compose_ip(address)
        self.assertEqual(compose_ip('172.16.1.4'), '172.16.1.4')
