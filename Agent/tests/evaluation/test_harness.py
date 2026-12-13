"""Run explicitly in the offline test container, with the dataset mounted."""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from biblioteca_agent.config import PROJECT_ROOT, settings
from biblioteca_agent.contracts import QueryRequest
from biblioteca_agent.model import ModelDefinition, model
from biblioteca_agent.runtime import AgentRuntime
from dataset import IDS, read_versioned
from harness import StubClient, execute_case, run_stub


DATASET = Path('/quality-docs/07_DATASET_EVALUACION.md')
FIXTURES = PROJECT_ROOT / 'tests/fixtures'
CATALOG = FIXTURES / 'harness_catalog.json'
STUB = FIXTURES / 'harness_stub.json'


class DatasetTests(unittest.TestCase):
    def test_markdown_and_json_preserve_all_cases_defaults_and_references(self):
        raw, cases = read_versioned(DATASET)
        self.assertEqual(tuple(c['case_id'] for c in cases), IDS)
        self.assertEqual(len(raw['cases']), 30)
        for original, resolved in zip(raw['cases'], cases):
            self.assertEqual(resolved, {**raw['defaults'], **original})
            self.assertIsNone(resolved['backend_snapshot'])
            self.assertEqual(resolved['conversation_mode'], 'independent')
            self.assertFalse(resolved['load_into_rag'])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'dataset.json'
            path.write_text(json.dumps(raw), encoding='utf-8')
            self.assertEqual(read_versioned(path), (raw, cases))
            raw['cases'][-1]['case_id'] = IDS[0]
            path.write_text(json.dumps(raw), encoding='utf-8')
            with self.assertRaises(ValueError):
                read_versioned(path)


class HarnessTests(unittest.IsolatedAsyncioTestCase):
    async def test_same_pipeline_with_pinned_rag_catalog_and_parser_retry(self):
        args = argparse.Namespace(cases_file=DATASET, snapshot_file=CATALOG,
                                   stub=STUB, ids='CASE-002,CASE-026', workers=1, max_cases=8)
        _, cases = read_versioned(DATASET)
        seen = []
        original = StubClient.create

        async def observe(client, **options):
            if options['tool_choice']['function']['name'] == 'classify_intent':
                seen.append(json.loads(options['messages'][1]['content']))
            return await original(client, **options)

        output = io.StringIO()
        with (redirect_stdout(output), patch.object(StubClient, 'create', observe),
              patch.object(ModelDefinition, 'endpoint', side_effect=AssertionError('no network'))):
            self.assertEqual(await run_stub(args), 0)
        manifest, covered, general = map(json.loads, output.getvalue().splitlines())
        self.assertEqual(manifest['ids'], ['CASE-002', 'CASE-026'])
        for payload, case in zip(seen, [cases[1], cases[1], cases[25]], strict=True):
            self.assertEqual(payload['prompt_actual'], case['user_prompt'])
            self.assertNotIn(case['expected_query'], json.dumps(payload, ensure_ascii=False))
            self.assertEqual(payload['evidencia']['consulta_anterior'], '')
        self.assertEqual(seen[0]['evidencia']['rag'][0]['notas'], 'FIXTURE_REDACTION_SENTINEL')
        self.assertEqual(seen[-1]['evidencia']['rag'], [])
        self.assertNotIn('FIXTURE_REDACTION_SENTINEL', output.getvalue())
        self.assertNotIn(cases[1]['user_prompt'], output.getvalue())
        self.assertTrue(covered['fixture_consumido'] and general['fixture_consumido'])
        self.assertTrue(covered['contrato_valido'] and general['contrato_valido'])
        self.assertEqual(covered['uso_inferencia'][0]['finish_reason'], 'length')
        self.assertEqual(covered['inferencias'][1]['roles'], ['system', 'user', 'user'])
        self.assertEqual(covered['ranking']['salida_ordenada']['plataformas_ordenadas'], [9903, 9904, None])
        self.assertTrue(covered['ranking']['hay_plan_plataformas'])
        self.assertEqual(general['ranking']['salida_ordenada']['estado'], 'informacion_insuficiente')
        self.assertEqual(general['ranking']['planes_generales'], 1)

    async def test_transport_error_uses_runtime_error_path_without_fallback(self):
        request = QueryRequest(prompt='Análisis técnico de ejemplo', catalog_digest='0' * 64)
        for steps, matched, error in (
            ([{'tool': 'classify_intent', 'error': 'connection'}], True, 'APIConnectionError'),
            ([], False, 'ValueError'),
        ):
            with (self.assertLogs('biblioteca_agent.runtime', 'ERROR'),
                  patch.object(ModelDefinition, 'endpoint', side_effect=AssertionError('no network'))):
                trace = await execute_case(request, steps, CATALOG)
            self.assertEqual(trace['ranking']['salida_ordenada']['estado'], 'error_sistema')
            self.assertIs(trace['fixture_consumido'], matched)
            self.assertEqual(trace['inferencias'][0]['error_tipo'], error)
            self.assertFalse(trace['uso_inferencia'][0]['completada'])
            self.assertFalse(trace['parsing'][0]['retorno_validado'])

    async def test_digest_mismatch_stops_before_runtime(self):
        args = argparse.Namespace(cases_file=DATASET, snapshot_file=FIXTURES / 'catalog.json',
                                   stub=STUB, ids='CASE-002', workers=1, max_cases=8)
        with patch('harness.snapshots.install', side_effect=AssertionError('must not install')):
            with self.assertRaisesRegex(ValueError, 'incompatible'):
                await run_stub(args)


class QwenDefaultsTests(unittest.IsolatedAsyncioTestCase):
    async def test_plain_runtime_uses_existing_qwen_constructor_and_options(self):
        runtime = AgentRuntime()
        fixture = json.loads(STUB.read_text())['cases']['CASE-002']
        sdk = AsyncMock(side_effect=StubClient(fixture['steps'][1:]).create)
        self.assertEqual(settings.classification_mode, 'stable')
        self.assertEqual(settings.inference_max_tokens, 384)
        self.assertEqual(settings.inference_request_timeout_seconds, 1800)
        self.assertEqual(model.name, 'qwen')
        self.assertEqual(model.served_model, 'biblioteca-qwen3-4b-instruct-2507')
        self.assertEqual(model.checkpoint, 'bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF')
        self.assertEqual(model.request_options, {})
        with (patch.object(ModelDefinition, 'endpoint', return_value=('http://127.0.0.1:9/v1', 'test-only')),
              patch('biblioteca_agent.runtime.AsyncOpenAI') as factory):
            factory.return_value.chat.completions.create = sdk
            intent = await runtime.classify('Inteligencia artificial en diagnóstico por imagen de cáncer de mama.', {})
            await runtime.verify_relevance(intent.tema, [], [])
            factory.assert_called_once_with(base_url='http://127.0.0.1:9/v1', api_key='test-only',
                                            timeout=1800, max_retries=0, default_headers={'Connection': 'close'})
        self.assertEqual(sdk.await_count, 2)
        for call, tool, limit in zip(sdk.await_args_list, ['classify_intent', 'verify_relevance'], [768, 1024]):
            opts = call.kwargs
            self.assertEqual(opts['model'], model.served_model)
            self.assertEqual(opts['temperature'], 0)
            self.assertFalse(opts['parallel_tool_calls'])
            self.assertEqual(opts['extra_body'], {})
            self.assertEqual(opts['max_tokens'], limit)
            self.assertEqual(opts['tool_choice']['function']['name'], tool)
