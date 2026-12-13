"""Canonical cases on the real runtime, with isolated providers and evidence."""
import asyncio
import json
import re
import sys
import time
from functools import partial

import httpx
from httpx import AsyncClient
from openai import AsyncOpenAI

from biblioteca_agent import snapshots
from biblioteca_agent.config import PROJECT_ROOT, settings
from biblioteca_agent.contracts import QueryRequest
from biblioteca_agent.model import model
from dataset import IDS, read_versioned
from harness import StubRuntime, TraceRuntime, canonical, digest, trace_case
from local_chain_review import deliver, receiver_path, send
from rag_pipe import SAMPLE as QUICK, decode_transfer


MAX_RAG_BYTES = 1_000_000


def sha256(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-f0-9]{64}', value):
        raise ValueError('Se necesita una huella SHA-256 válida.')
    return value


def local_endpoint(value):
    # Require a literal loopback URI. No DNS, credentials, query or IDNA forms.
    match = re.fullmatch(r'http://127\.0\.0\.1:([1-9][0-9]{0,4})/v1', value)
    if not match or int(match[1]) > 65535:
        raise ValueError('El destino debe ser loopback IPv4 literal y /v1.')
    return value


class LocalQwenRuntime(TraceRuntime):
    def __init__(self, endpoint, mode='local_qwen'):
        super().__init__(mode)
        self.endpoint = endpoint

    def client_for(self, definition):
        if self.client is None:
            base, key = definition.endpoint()
            if local_endpoint(base) != self.endpoint:
                raise ValueError('El destino local cambió.')
            target = httpx.URL(self.endpoint + '/chat/completions')

            async def check_destination(request):
                if request.url != target or request.method != 'POST':
                    raise httpx.RequestError('Destino no permitido.', request=request)

            # Use the same SDK/options as AgentRuntime.client_for, with a
            # stricter HTTP transport for this test-only entry point.
            self.client = AsyncOpenAI(base_url=base, api_key=key,
                timeout=settings.inference_request_timeout_seconds, max_retries=0,
                default_headers={'Connection': 'close'},
                http_client=AsyncClient(trust_env=False, follow_redirects=False,
                                        event_hooks={'request': [check_destination]}))
        return self.client


def read_bounded(path, maximum):
    with path.open('rb') as stream:
        raw = stream.read(maximum + 1)
    if len(raw) > maximum:
        raise ValueError('Entrada supera el límite admitido.')
    return raw


def select_cases(args):
    raw = read_bounded(args.cases_file, 1_000_000)
    dataset, cases = read_versioned(args.cases_file, raw=raw)
    if args.technical:
        if args.ids not in ('', 'all'):
            raise ValueError('El modo técnico requiere los 30 IDs.')
        requested = IDS
    elif args.ids == 'sample':
        requested = QUICK
    elif args.ids == 'all':
        requested = IDS
    else:
        requested = tuple(args.ids.split(','))
    selected = [case for case in cases if case['case_id'] in requested]
    if not selected or len(requested) != len(selected) or len(selected) > args.max_cases or args.workers != 1:
        raise ValueError('Selección de IDs o límite incompatible.')
    return dataset, selected, digest(raw)


def rag_inputs(args, selection, dataset_hash, catalog_hash):
    record = {'recuperacion': 'NOT_RUN', 'contexto': 'omitido', 'replay': False,
              'estado_fuente': 'no_determinado'}
    if args.rag_metadata:
        raw = read_bounded(args.rag_metadata, 100_000)
        meta = json.loads(raw)
        if meta['schema_version'] != 1:
            raise ValueError('No se admite esa versión de metadatos.')
        record.update(metadata_sha256=digest(raw), huella_agregada=sha256(meta['aggregate_sha256']),
                      estado_fuente='evidencia_agregada_reportada')
    if not args.rag_context_stdin:
        return record, {}
    if not args.rag_metadata or sys.stdin.isatty():
        raise ValueError('El contexto efímero requiere pipe y metadatos fijados.')
    raw = sys.stdin.buffer.read(MAX_RAG_BYTES + 1)
    if len(raw) > MAX_RAG_BYTES:
        raise ValueError('El contexto supera el límite admitido.')
    if getattr(args, 'rag_local_producer', False):
        cases, outcomes = decode_transfer(raw, selection, dataset_hash, catalog_hash,
                                          record['metadata_sha256'], record['huella_agregada'])
        return {**record, 'contexto': 'preestablecido_efimero',
                'recuperacion': 'ejecutada_por_productor_local_reportada',
                'seleccion_por_caso': outcomes}, cases
    data = json.loads(raw)
    if (data['schema_version'] != 1 or data['dataset_sha256'] != dataset_hash
            or data['catalog_sha256'] != catalog_hash or data['metadata_sha256'] != record['metadata_sha256']
            or set(data['cases']) != set(selection)
            or any(not isinstance(examples, list) for examples in data['cases'].values())):
        raise ValueError('Contexto incompatible con los insumos fijados.')
    return {**record, 'contexto': 'preestablecido_efimero'}, data['cases']


def pipeline_fingerprint():
    files = [*sorted((PROJECT_ROOT / 'src/biblioteca_agent').rglob('*.py')),
             *sorted((PROJECT_ROOT / 'scripts').glob('*.py')),
             *sorted(p for p in (PROJECT_ROOT / 'resources').rglob('*') if p.is_file())]
    return digest(canonical([(str(p.relative_to(PROJECT_ROOT)), digest(p.read_bytes())) for p in files]))


async def run_canonical(args):
    if not (args.cases_file and args.snapshot_file and args.catalog_origin and args.catalog_sha256):
        raise ValueError('Se requiere dataset, catálogo, origen y digest explícitos.')
    if args.case_deadline is not None and not 1 <= args.case_deadline <= 14400:
        raise ValueError('Deadline por caso fuera de rango.')
    modal_qwen = bool(getattr(args, 'modal_qwen', False))
    endpoint = None
    if args.local_qwen or modal_qwen:
        if model.name != args.model:
            raise ValueError('El perfil solicitado no coincide con el configurado.')
        if args.local_qwen:
            sha256(args.gguf_sha256)
        elif args.gguf_sha256:
            raise ValueError('El GGUF solo aplica a local_qwen.')
        endpoint = local_endpoint(model.base_url)
        if not model.configured():
            raise ValueError('La réplica local no está configurada.')
    elif args.gguf_sha256:
        raise ValueError('El GGUF solo aplica a local_qwen.')
    dataset, selected, dataset_hash = select_cases(args)
    selection = [case['case_id'] for case in selected]
    strict_rag = getattr(args, 'rag_local_producer', False)
    review = getattr(args, 'review_socket', None)
    if strict_rag and (not endpoint or not args.rag_context_stdin or tuple(selection) != QUICK):
        raise ValueError('El productor local exige modo Qwen, stdin y la muestra fija.')
    if review:
        if not strict_rag:
            raise ValueError('La revisión explícita requiere la muestra y el productor estricto.')
        receiver_path(review)
    snapshot = json.loads(read_bounded(args.snapshot_file, 50_000_000))
    if args.catalog_origin == 'public_snapshot' and set(snapshot) != {
            'schema_version', 'programas', 'areas', 'filtros', 'plataformas', 'revistas'}:
        raise ValueError('El catálogo público no tiene la forma de la proyección.')
    catalog_hash = digest(canonical(snapshot))
    if catalog_hash != sha256(args.catalog_sha256):
        raise ValueError('El catálogo no coincide con el digest esperado.')
    stub_hash, steps = None, {}
    if args.technical:
        raw = read_bounded(args.technical, 5_000_000)
        fixture = json.loads(raw)
        steps = fixture['cases']
        if (fixture['schema_version'] != 1 or fixture['synthetic'] is not True
                or fixture['dataset_sha256'] != dataset_hash or fixture['catalog_digest'] != catalog_hash
                or set(steps) != set(selection)
                or any(not isinstance(entries, list) for entries in steps.values())):
            raise ValueError('Fixture técnico incompatible con los insumos.')
        stub_hash = digest(raw)
    rag, context = rag_inputs(args, selection, dataset_hash, catalog_hash)
    jobs = [(case['case_id'], QueryRequest(prompt=case['user_prompt'], catalog_digest=catalog_hash,
                                          rag_examples=context.get(case['case_id'], [])))
            for case in selected]
    path = snapshots.install(catalog_hash, snapshot)
    if digest(path.read_bytes()) != catalog_hash:
        raise ValueError('Archivo fijado incompatible.')
    if review:
        send(review, {'control': 'ready'})
    manifest = {'modo': 'modal_qwen' if modal_qwen else 'local_qwen' if endpoint else 'technical',
                'inferencia': 'modal_qwen_gpu' if modal_qwen else 'local_qwen' if endpoint else 'stub_sintetico',
                'dataset': dataset['dataset_id'], 'version': dataset['version'], 'dataset_sha256': dataset_hash,
                'catalog_sha256': catalog_hash, 'catalogo_origen_declarado': args.catalog_origin,
                'catalogo_schema': snapshot['schema_version'], 'backend': 'NOT_RUN',
                'rag': rag, 'ids': selection, 'max_cases': args.max_cases,
                'deadline_caso_segundos': args.case_deadline, 'pipeline_sha256': pipeline_fingerprint(),
                'fixture_inferencia_sha256': stub_hash}
    if endpoint and modal_qwen:
        manifest.update(perfil=args.model, modelo=model.served_model,
                        checkpoint='Qwen/Qwen3-4B-Instruct-2507', runtime='vLLM',
                        destino='loopback_literal_dentro_de_modal_gpu',
                        timeout_sdk_segundos=settings.inference_request_timeout_seconds,
                        clasificacion=settings.classification_mode)
    elif endpoint:
        manifest.update(perfil=args.model, gguf_sha256_reportado=args.gguf_sha256,
                        destino='loopback_literal_sin_proxy_ni_redirect',
                        timeout_sdk_segundos=settings.inference_request_timeout_seconds,
                        clasificacion=settings.classification_mode)
    if review:
        manifest['revision_literal'] = 'local_efimera_filtrada'
    print(json.dumps(manifest, allow_nan=False), flush=True)
    failed = timed_out = False
    for case_id, request in jobs:
        if timed_out:
            print(json.dumps({'id': case_id, 'estado_tecnico': 'NOT_RUN',
                              'motivo': 'deadline_caso_previo', 'evaluacion_semantica': 'NOT_RUN'}), flush=True)
            continue
        runtime = (LocalQwenRuntime(endpoint, mode='modal_qwen' if modal_qwen else 'local_qwen')
                   if endpoint else StubRuntime(steps[case_id]))
        started = time.monotonic()
        try:
            async with asyncio.timeout(args.case_deadline):
                if review:
                    trace = await trace_case(request, runtime, path, review=partial(deliver, review, case_id))
                else:
                    trace = await trace_case(request, runtime, path)
        except TimeoutError:
            trace = {'estado_tecnico': 'TIMEOUT', 'contrato_valido': None,
                     'segundos_hasta_cancelacion': round(time.monotonic() - started, 4), 'evaluacion_semantica': 'NOT_RUN'}
            failed = timed_out = True
        else:
            trace['rag_consumido']['contexto'] = rag['contexto']
            if rag['contexto'] == 'omitido':
                trace['rag_consumido'].pop('cantidad')
            failed |= trace['ranking']['salida_ordenada']['estado'] == 'error_sistema' or not trace.get('fixture_consumido', True)
        finally:
            await runtime.stop()
        print(json.dumps({'id': case_id, **trace}, allow_nan=False), flush=True)
    return int(failed)
