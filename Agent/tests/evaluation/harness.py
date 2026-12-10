"""Offline harness; this module is not imported or packaged by the Agent API."""
import hashlib
import json
import logging
import re
import time
from types import SimpleNamespace

from httpx import Request
from openai import APIConnectionError, OpenAIError
from openai.types.chat import ChatCompletion

from biblioteca_agent import snapshots
from biblioteca_agent.contracts import QueryRequest, RecommendationResponse
from biblioteca_agent.model import model
from biblioteca_agent.request_context import analysis, catalog_path, tool_cache
from biblioteca_agent.runtime import AgentRuntime

from dataset import read_versioned


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def safe_inference_usage(rows):
    # The SDK can construct a response without strict validation of remote data.
    safe = []
    for row in rows:
        reason = row['finish_reason']
        if reason not in ('stop', 'length', 'tool_calls', 'content_filter', 'function_call', None):
            reason = 'desconocido'
        entry = {key: row[key] for key in ('etapa', 'segundos', 'max_tokens', 'completada') if key in row}
        for key in ('tokens_entrada', 'tokens_salida', 'tokens_total'):
            value = row[key]
            entry[key] = value if type(value) is int and value >= 0 else None
        safe.append({**entry, 'finish_reason': reason})
    return safe


class StubClient:
    """Scripted SDK double: no network and no fallback to a real client."""
    def __init__(self, steps):
        self.chat = SimpleNamespace(completions=self)
        self.steps = iter(steps)
        self.mismatch = False

    async def create(self, **options):
        step = next(self.steps, None)
        expected = options['tool_choice']['function']['name']
        if (step is None or step.get('tool') != expected
                or expected not in [tool['function']['name'] for tool in options['tools']]
                or not options['messages']):
            self.mismatch = True
            raise ValueError('Llamada no contemplada en el fixture.')
        if step.get('error') == 'connection' and 'completion' not in step:
            raise APIConnectionError(request=Request('POST', 'http://stub.invalid/v1/chat/completions'))
        completion = ChatCompletion.model_validate(step['completion'])
        if not completion.choices:
            raise ValueError('El fixture debe incluir al menos una alternativa.')
        return completion

    def consumed(self):
        return not self.mismatch and next(self.steps, None) is None


class TraceRuntime(AgentRuntime):
    """Traces inherited completion, SDK protocol, parsing and orchestration."""
    def __init__(self, mode):
        super().__init__()
        self.mode = mode
        self.calls = []
        self.tools = []
        self.parsing = []

    async def completion(self, stage, **options):
        row = {'etapa': stage, 'modo': self.mode,
               'roles': [message['role'] for message in options['messages']],
               'caracteres_por_mensaje': [len(message['content']) for message in options['messages']],
               'herramienta_forzada': options['tool_choice']['function']['name'],
               'temperature': options['temperature'], 'max_tokens': options['max_tokens'],
               'parallel_tool_calls': options['parallel_tool_calls']}
        self.calls.append(row)
        try:
            result = await super().completion(stage, **options)
            choice = result.choices[0] if result.choices else None
            row['respuesta'] = {'alternativas': len(result.choices),
                'tool_calls': [{'argumentos_caracteres': len(call.function.arguments)}
                               for call in (choice.message.tool_calls or []) if call.type == 'function'] if choice else []}
            return result
        except (ValueError, OpenAIError) as exc:
            row['error_tipo'] = type(exc).__name__
            raise

    async def script(self, name, args):
        cache = tool_cache.get()
        cached = cache is not None and (name, json.dumps(args, sort_keys=True, ensure_ascii=False)) in cache
        row = {'herramienta': name, 'modo': 'cache_peticion' if cached else 'ejecutado'}
        self.tools.append(row)
        started = time.monotonic()
        try:
            output = await super().script(name, args)
            for key, field in (('programas', 'programa_id' if name == 'get_programs_from_areas' else 'id'),
                               ('areas', 'id'), ('filtros', 'id'), ('sintaxis', 'plataforma_id')):
                if isinstance(output.get(key), list):
                    row[key + '_ids'] = [entry[field] for entry in output[key]
                                        if isinstance(entry, dict) and type(entry.get(field)) is int]
            if name == 'get_platforms_related_to_programs':
                row['programas_solicitados'] = args['programas']
                row['filtros_ids'] = [int(key) for key in args['filtros'] if str(key).isdigit()]
                row['cobertura'] = [{k: entry[k] for k in ('plataforma_id', 'cantidad_revistas_total')}
                                    for entry in output['plataformas']]
            return output
        except (ValueError, OSError) as exc:
            row['error_tipo'] = type(exc).__name__
            raise
        finally:
            row['segundos'] = round(time.monotonic() - started, 4)

    async def _parse(self, stage, operation, *args):
        started = time.monotonic()
        row = {'etapa': stage, 'modo': 'ejecutado'}
        self.parsing.append(row)
        try:
            parsed = await operation(*args)
            row['retorno_validado'] = True
            return parsed
        except (ValueError, OpenAIError) as exc:
            row['retorno_validado'] = False
            row['error_tipo'] = type(exc).__name__
            raise
        finally:
            row['segundos_incluye_inferencia'] = round(time.monotonic() - started, 4)

    async def classify(self, *args):
        return await self._parse('intencion', super().classify, *args)

    async def verify_relevance(self, *args):
        return await self._parse('pertinencia', super().verify_relevance, *args)


class StubRuntime(TraceRuntime):
    def __init__(self, steps):
        super().__init__('stub')
        self.stub = StubClient(steps)

    def client_for(self, definition):
        return self.stub


async def execute_case(request, steps, snapshot_file):
    return await trace_case(request, StubRuntime(steps), snapshot_file, fixture_rag=True)


async def trace_case(request, runtime, snapshot_file, *, fixture_rag=False, review=None):
    details = {}
    trace_token = analysis.set(details)
    path_token = catalog_path.set(snapshot_file)
    try:
        result = RecommendationResponse.model_validate(await runtime.run(request))
        expose_chains = (runtime.mode == 'modal_qwen' and not fixture_rag
                         and not request.rag_examples and not details.get('rag'))
        chains = []
        for search in result.busquedas:
            row = {'plataforma_id': search.plataforma_id, 'caracteres': len(search.cadena)}
            if expose_chains:
                row['cadena'] = search.cadena
            chains.append(row)
        output = {'estado': result.estado,
                  'programas': [{'id': p.id, 'puntuacion': p.puntuacion} for p in result.programas_seleccionados],
                  'plataformas_ordenadas': list(dict.fromkeys(s.plataforma_id for s in result.busquedas)),
                  'cadenas': chains,
                  'filtros_no_aplicados': len(result.filtros_no_aplicados)}
        provider = {'stub': 'StubClient', 'local_qwen': 'llama.cpp_local',
                    'modal_qwen': 'Modal GPU'}[runtime.mode]
        trace = {'proveedor': provider,
                'modelo_solicitado': model.served_model if runtime.mode in ('local_qwen', 'modal_qwen') else None,
                'plantilla_clasificacion_sha256': digest(runtime.runtime_prompt.encode()),
                'modo_clasificacion': runtime.classification_mode,
                'contexto_y_prompt': ('construidos_por_runtime; contenido_omitido'
                                     if runtime.calls else 'sin_llamada_de_inferencia'),
                'herramientas_locales': runtime.tools, 'inferencias': runtime.calls,
                'uso_inferencia': safe_inference_usage(details.get('inferencias', [])), 'parsing': runtime.parsing,
                'ranking': {'areas_recuperadas': details.get('areas_recuperadas', []),
                            'areas_verificadas': details.get('verificacion_pertinencia', {}).get('areas', []),
                            'hay_plan_plataformas': 'plan_busqueda' in details,
                            'planes_generales': len(details.get('planes_generales', [])),
                            'salida_ordenada': output},
                'rag_consumido': [{'id': item['id'] if re.fullmatch(r'fixture-guide-[0-9]+', item['id']) else None,
                                  'revision_id': item['revision_id'], 'similarity': item['similarity']}
                                  for item in details.get('rag', [])] if fixture_rag else
                                 {'cantidad': len(details.get('rag', [])), 'identificadores_omitidos': True},
                'contrato_valido': True,
                'segundos_runtime': details['segundos_total'], 'evaluacion_semantica': 'NOT_RUN'}
        if runtime.mode == 'stub':
            trace['fixture_consumido'] = runtime.stub.consumed()
        if review is not None:
            trace['revision_local_cadenas'] = review(request, result)
        return trace
    finally:
        catalog_path.reset(path_token)
        analysis.reset(trace_token)


async def run_stub(args):
    dataset, cases = read_versioned(args.cases_file)
    requested = args.ids.split(',')
    selected = [case for case in cases if case['case_id'] in requested]
    if len(requested) != len(selected) or len(selected) > args.max_cases or args.workers != 1:
        raise ValueError('Selección de IDs o número de workers incompatible.')
    snapshot = json.loads(args.snapshot_file.read_text(encoding='utf-8'))
    script = json.loads(args.stub.read_text(encoding='utf-8'))
    catalog_digest = digest(canonical(snapshot))
    dataset_digest = digest(args.cases_file.read_bytes())
    if (script['schema_version'] != 1 or script['synthetic'] is not True
            or script['dataset_sha256'] != dataset_digest or script['catalog_digest'] != catalog_digest):
        raise ValueError('Fixture incompatible con el dataset o catálogo fijado.')
    jobs = []
    for case in selected:
        case_id = case['case_id']
        fixture = script['cases'][case_id]
        if not isinstance(fixture['steps'], list):
            raise ValueError('Secuencia de stub inválida.')
        # Only the canonical user prompt crosses the dataset/DTO boundary.
        request = QueryRequest(prompt=case['user_prompt'], catalog_digest=catalog_digest,
                               rag_examples=fixture['rag_examples'])
        jobs.append((case_id, request, fixture['steps']))
    path = snapshots.install(catalog_digest, snapshot)
    if digest(path.read_bytes()) != catalog_digest:
        raise ValueError('El archivo fijado no coincide con el digest.')
    print(json.dumps({'modo': 'stub', 'alcance': 'runtime_con_fixtures_sinteticos',
                      'dataset': dataset['dataset_id'], 'version': dataset['version'],
                      'dataset_sha256': dataset_digest, 'catalog_digest': catalog_digest,
                      'catalogo_origen': 'fixture_fijado', 'rag_origen': 'ejemplos_fijados_por_caso',
                      'catalogo_schema': snapshot['schema_version'],
                      'revistas_en_fixture_ids': [row['id'] for row in snapshot['revistas'] if type(row.get('id')) is int],
                      'backend': 'NOT_RUN', 'embedding_y_ranking_rag': 'NOT_RUN',
                      'fixture_sha256': digest(args.stub.read_bytes()),
                      'ids': [case_id for case_id, _, _ in jobs]}), flush=True)
    # The production exception logger can include validation text.
    logger = logging.getLogger('biblioteca_agent.runtime')
    was_disabled = logger.disabled
    logger.disabled = True
    try:
        failed = False
        for case_id, request, steps in jobs:
            trace = await execute_case(request, steps, path)
            failed |= not trace['fixture_consumido'] or trace['ranking']['salida_ordenada']['estado'] == 'error_sistema'
            print(json.dumps({'id': case_id, **trace}), flush=True)
    finally:
        logger.disabled = was_disabled
    return int(failed)
