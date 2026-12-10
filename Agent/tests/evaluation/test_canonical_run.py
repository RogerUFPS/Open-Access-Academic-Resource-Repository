"""Container-only checks; no live RAG, Qwen or backend."""
import argparse
import asyncio
from contextlib import redirect_stdout
from dataclasses import replace
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from biblioteca_agent.model import model, ModelDefinition
from canonical_run import QUICK, LocalQwenRuntime, local_endpoint, rag_inputs, run_canonical, select_cases
from dataset import IDS
from harness import StubClient, canonical, digest, safe_inference_usage


DATASET = Path('/quality-docs/07_DATASET_EVALUACION.md')
CATALOG = Path('/app/tests/fixtures/harness_catalog.json')
STUB = Path('/app/tests/fixtures/harness_stub.json')


def options(**overrides):
    args = dict(technical=None, local_qwen=True, cases_file=DATASET, snapshot_file=CATALOG,
                catalog_origin='synthetic_fixture', catalog_sha256=digest(canonical(json.loads(CATALOG.read_bytes()))),
                case_deadline=None, gguf_sha256='a' * 64, model='qwen', ids='sample', max_cases=8,
                workers=1, rag_metadata=None, rag_context_stdin=False)
    return argparse.Namespace(**{**args, **overrides})


def completion(prompt):
    return {'id': 'fixture', 'object': 'chat.completion', 'created': 1, 'model': 'fixture',
            'choices': [{'index': 0, 'finish_reason': 'tool_calls', 'message': {
                'role': 'assistant', 'content': None, 'tool_calls': [{'id': 'fixture', 'type': 'function',
                    'function': {'name': 'classify_intent', 'arguments': json.dumps({
                        # This branch exercises parser orchestration; it is not a judgment about the case.
                        'tipo': 'fuera_de_tema', 'tema': prompt, 'idioma': 'es',
                        'requiere_aclaracion': False, 'aclaracion': '', 'aspecto_aclaracion': ''})}}]}}]}


class CanonicalTests(unittest.IsolatedAsyncioTestCase):
    async def test_technical_runs_all_30_on_fixture_with_exact_prompt_and_no_network(self):
        args = options(technical=True, local_qwen=False, ids='', max_cases=30, gguf_sha256=None)
        dataset, cases, dataset_hash = select_cases(args)
        seen = []
        original = StubClient.create

        async def observe(client, **kwargs):
            seen.append(json.loads(kwargs['messages'][1]['content']))
            return await original(client, **kwargs)

        fixture = {'schema_version': 1, 'synthetic': True, 'dataset_sha256': dataset_hash,
                   'catalog_digest': args.catalog_sha256, 'cases': {
                       case['case_id']: [{'tool': 'classify_intent', 'completion': completion(case['user_prompt'])}]
                       for case in cases}}
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            args.technical = Path(tmp) / 'technical.json'
            args.technical.write_bytes(canonical(fixture))
            with (redirect_stdout(output), patch.object(StubClient, 'create', observe),
                  patch.object(ModelDefinition, 'endpoint', side_effect=AssertionError('network forbidden'))):
                self.assertEqual(await run_canonical(args), 0)
        manifest, *traces = map(json.loads, output.getvalue().splitlines())
        self.assertEqual(manifest['ids'], list(IDS))
        self.assertEqual(manifest['inferencia'], 'stub_sintetico')
        self.assertEqual(manifest['catalogo_origen_declarado'], 'synthetic_fixture')
        self.assertEqual(manifest['rag']['estado_fuente'], 'no_determinado')
        self.assertEqual(manifest['rag']['contexto'], 'omitido')
        self.assertTrue(all(row['fixture_consumido'] and row['contrato_valido'] for row in traces))
        self.assertTrue(all(row['rag_consumido'] == {'contexto': 'omitido', 'identificadores_omitidos': True} for row in traces))
        self.assertEqual(len(seen), 30)
        for payload, case in zip(seen, dataset['cases'], strict=True):
            self.assertEqual(payload['prompt_actual'], case['user_prompt'])
            self.assertEqual(payload['evidencia']['consulta_anterior'], '')
            self.assertNotIn(case['expected_query'], json.dumps(payload, ensure_ascii=False))

    async def test_local_sample_uses_real_sdk_protocol_on_mock_http_only(self):
        args = options()
        _, cases, _ = select_cases(args)
        seen = []
        make_client = httpx.AsyncClient

        def respond(request):
            self.assertEqual(str(request.url), 'http://127.0.0.1:8123/v1/chat/completions')
            self.assertEqual(request.headers['Connection'], 'close')
            payload = json.loads(request.content)
            content = json.loads(payload['messages'][1]['content'])
            seen.append((content, payload))
            return httpx.Response(200, json=completion(content['prompt_actual']))

        def transport(**kwargs):
            self.assertIs(kwargs['trust_env'], False)
            self.assertIs(kwargs['follow_redirects'], False)
            return make_client(**kwargs, transport=httpx.MockTransport(respond))

        output = io.StringIO()
        with (redirect_stdout(output), patch.object(model, 'definition', replace(
                model.definition, base_url='http://127.0.0.1:8123/v1', api_key='SENTINEL_NEVER_LOG')),
              patch('canonical_run.AsyncClient', side_effect=transport)):
            self.assertEqual(await run_canonical(args), 0)
        manifest, *traces = map(json.loads, output.getvalue().splitlines())
        self.assertEqual(manifest['ids'], list(QUICK))
        self.assertEqual(manifest['timeout_sdk_segundos'], 1800)
        self.assertTrue(all(row['contrato_valido'] for row in traces))
        self.assertNotIn('SENTINEL_NEVER_LOG', output.getvalue())
        self.assertNotIn('127.0.0.1', output.getvalue())
        for (content, payload), case in zip(seen, cases, strict=True):
            self.assertEqual(content['prompt_actual'], case['user_prompt'])
            self.assertEqual(content['evidencia']['consulta_anterior'], '')
            self.assertNotIn(case['expected_query'], json.dumps(payload, ensure_ascii=False))
            self.assertEqual(payload['model'], 'biblioteca-qwen3-4b-instruct-2507')
            self.assertEqual(payload['temperature'], 0)
            self.assertEqual(payload['max_tokens'], 768)
            self.assertFalse(payload['parallel_tool_calls'])

    async def test_modal_mode_runs_only_through_loopback_and_marks_gpu_provider(self):
        args = options(local_qwen=False, modal_qwen=True, gguf_sha256=None, ids='CASE-001')
        seen = []
        make_client = httpx.AsyncClient

        def respond(request):
            self.assertEqual(str(request.url), 'http://127.0.0.1:8123/v1/chat/completions')
            self.assertEqual(request.headers['Connection'], 'close')
            payload = json.loads(request.content)
            self.assertEqual(payload['model'], 'biblioteca-qwen3-4b-instruct-2507')
            seen.append(payload)
            return httpx.Response(200, json=completion('consulta Modal'))

        def transport(**kwargs):
            self.assertIs(kwargs['trust_env'], False)
            self.assertIs(kwargs['follow_redirects'], False)
            return make_client(**kwargs, transport=httpx.MockTransport(respond))

        output = io.StringIO()
        with (redirect_stdout(output), patch.object(model, 'definition', replace(
                model.definition, base_url='http://127.0.0.1:8123/v1', api_key='test-only')),
              patch('canonical_run.AsyncClient', side_effect=transport)):
            self.assertEqual(await run_canonical(args), 0)
        manifest, trace = map(json.loads, output.getvalue().splitlines())
        self.assertEqual(manifest['modo'], 'modal_qwen')
        self.assertEqual(manifest['inferencia'], 'modal_qwen_gpu')
        self.assertEqual(manifest['checkpoint'], 'Qwen/Qwen3-4B-Instruct-2507')
        self.assertEqual(trace['proveedor'], 'Modal GPU')
        self.assertEqual(trace['modelo_solicitado'], 'biblioteca-qwen3-4b-instruct-2507')
        self.assertEqual(len(seen), 1)
        self.assertNotIn('127.0.0.1', output.getvalue())

    def test_unvalidated_sdk_metadata_cannot_echo_free_text(self):
        row = {'finish_reason': 'PRIVATE_SENTINEL', 'tokens_entrada': 'PRIVATE_SENTINEL',
               'tokens_salida': -1, 'tokens_total': 5}
        self.assertEqual(safe_inference_usage([row]), [{
            'finish_reason': 'desconocido', 'tokens_entrada': None, 'tokens_salida': None, 'tokens_total': 5}])

    async def test_external_endpoints_and_redirect_blocked(self):
        for host in ('https://127.0.0.1:8123/v1', 'http://localhost:8123/v1', 'http://10.0.0.1:8123/v1',
                     'http://127.0.0.1.example.invalid:8123/v1', 'http://127.0.0.1:8123/v1?target=external',
                     'http://127.0.0.1:8123@external.invalid/v1', 'http://127.1:1/v1',
                     'http://[::1]:8123/v1', 'http://127.0.0.1:65536/v1'):
            with self.subTest(host=host), self.assertRaises(ValueError):
                local_endpoint(host)
        with (patch.object(model, 'definition', replace(model.definition, base_url='http://external.invalid:8123/v1')),
              patch('canonical_run.snapshots.install', side_effect=AssertionError('must fail before preparing cases'))):
            with self.assertRaisesRegex(ValueError, 'loopback'):
                await run_canonical(options())
        seen = []
        make_client = httpx.AsyncClient

        def redirect(request):
            seen.append(str(request.url))
            return httpx.Response(307, headers={'Location': 'http://external.invalid/v1/chat/completions'})

        base = 'http://127.0.0.1:8123/v1'
        runtime = LocalQwenRuntime(base)
        try:
            from openai import APIStatusError
            with (patch.object(model, 'definition', replace(model.definition, base_url=base, api_key='fake')),
                  patch('canonical_run.AsyncClient',
                        side_effect=lambda **kw: make_client(**kw, transport=httpx.MockTransport(redirect)))):
                with self.assertRaises(APIStatusError):
                    await runtime.classify('Consulta de prueba', {})
        finally:
            await runtime.stop()
        self.assertEqual(seen, [base + '/chat/completions'])

    async def test_limits_and_per_case_timeout(self):
        with self.assertRaises(ValueError):
            select_cases(options(ids='all', max_cases=29))
        with self.assertRaises(ValueError):
            select_cases(options(ids='CASE-001,CASE-001'))
        with self.assertRaises(ValueError):
            select_cases(options(technical=True, ids='CASE-001'))
        with self.assertRaises(ValueError):
            await run_canonical(options(case_deadline=0))
        self.assertEqual(len(select_cases(options(ids='all', max_cases=30))[1]), 30)
        output = io.StringIO()
        async def timeout(*_):
            await asyncio.sleep(30)
        with (redirect_stdout(output), patch.object(model, 'definition', replace(
                model.definition, base_url='http://127.0.0.1:8123/v1', api_key='fake')),
              patch('canonical_run.trace_case', side_effect=timeout) as run):
            self.assertEqual(await run_canonical(options(ids='CASE-001,CASE-002', case_deadline=1)), 1)
            run.assert_awaited_once()
        _, trace, pending = map(json.loads, output.getvalue().splitlines())
        self.assertEqual(trace['estado_tecnico'], 'TIMEOUT')
        self.assertEqual(pending['estado_tecnico'], 'NOT_RUN')

    async def test_ephemeral_context_is_bound_and_private_ids_not_persisted(self):
        args = options(ids='CASE-002', rag_context_stdin=True)
        _, _, dataset_hash = select_cases(args)
        raw = canonical({'schema_version': 1, 'aggregate_sha256': 'b' * 64})
        sentinel = json.loads(STUB.read_bytes())['cases']['CASE-002']['rag_examples'][0]
        with tempfile.TemporaryDirectory() as tmp:
            args.rag_metadata = Path(tmp) / 'rag.json'
            args.rag_metadata.write_bytes(raw)
            payload = {'schema_version': 1, 'dataset_sha256': dataset_hash, 'catalog_sha256': args.catalog_sha256,
                       'metadata_sha256': digest(raw), 'cases': {'CASE-002': [sentinel]}}
            output = io.StringIO()
            with (redirect_stdout(output), patch.object(model, 'definition', replace(
                    model.definition, base_url='http://127.0.0.1:8123/v1', api_key='fake')),
                  patch('canonical_run.sys.stdin', SimpleNamespace(isatty=lambda: False, buffer=io.BytesIO(canonical(payload)))),
                  patch.object(LocalQwenRuntime, 'client_for', return_value=StubClient([{
                      'tool': 'classify_intent', 'completion': completion('consulta técnica')}]))):
                self.assertEqual(await run_canonical(args), 0)
            manifest, trace = map(json.loads, output.getvalue().splitlines())
            self.assertEqual(manifest['rag']['contexto'], 'preestablecido_efimero')
            self.assertEqual(manifest['rag']['recuperacion'], 'NOT_RUN')
            self.assertFalse(manifest['rag']['replay'])
            self.assertEqual(trace['rag_consumido']['cantidad'], 1)
            self.assertNotIn(sentinel['id'], output.getvalue())
            self.assertNotIn(str(sentinel['revision_id']), output.getvalue())
            self.assertNotIn(sentinel['notas'], output.getvalue())
            payload['metadata_sha256'] = '0' * 64
            with (patch('canonical_run.sys.stdin', SimpleNamespace(isatty=lambda: False, buffer=io.BytesIO(canonical(payload)))),
                  self.assertRaisesRegex(ValueError, 'incompatible')):
                rag_inputs(args, ['CASE-002'], dataset_hash, args.catalog_sha256)
