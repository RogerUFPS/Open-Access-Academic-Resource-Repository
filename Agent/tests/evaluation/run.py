"""Evaluación explícita: Backend (legado), replay de salida o runtime aislado."""
import argparse
import hashlib
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys
import threading
import time

from scoring import score


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--snapshot-file', type=Path, help='Catálogo público grabado; evita consultar la base de datos.')
    parser.add_argument('--cases-file', type=Path)
    parser.add_argument('--model', choices=['qwen', 'qwen3', 'qwen35'], default='qwen')
    parser.add_argument('--group', choices=['ajuste', 'reservado', 'todos'])
    parser.add_argument('--ids', default='')
    parser.add_argument('--workers', type=int, choices=[1, 2], default=1)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--live', action='store_true', help='Modo legado: autoriza llamadas al endpoint configurado.')
    modes.add_argument('--replay', type=Path, help='Modo legado: puntúa JSONL de salidas, no reinyecta inferencia.')
    modes.add_argument('--stub', type=Path, help='Fixture estructurado; runtime local con catálogo y RAG fijados.')
    modes.add_argument('--technical', type=Path, help='30 IDs canónicos; inferencia sintética y catálogo fijado.')
    modes.add_argument('--local-qwen', action='store_true', help='Runtime canónico; Qwen en loopback literal.')
    modes.add_argument('--modal-qwen', action='store_true', help='Runtime canónico ejecutado en Modal GPU.')
    parser.add_argument('--catalog-origin', choices=['public_snapshot', 'synthetic_fixture'])
    parser.add_argument('--catalog-sha256')
    parser.add_argument('--gguf-sha256', help='Huella del artefacto local verificado por el operador.')
    parser.add_argument('--rag-metadata', type=Path, help='Metadatos y huella agregada RAG; no es replay.')
    parser.add_argument('--rag-context-stdin', action='store_true', help='Ejemplos preseleccionados efímeros autorizados.')
    parser.add_argument('--rag-local-producer', action='store_true', help='Exige pipe local v2 verificado para la muestra.')
    parser.add_argument('--review-socket', type=Path, help='Canal Unix efímero de revisión local de cadenas.')
    parser.add_argument('--case-deadline', type=int, help='Límite opcional del runtime por caso en segundos (1..14400).')
    parser.add_argument('--max-cases', type=int, help='Máximo (1..100); 30 técnico, 8 otros modos por defecto.')
    parser.add_argument('--timeout', type=int, help='Límite legado por consulta, incluido arranque en frío (1..900 s).')
    args = parser.parse_args()
    canonical_mode = bool(args.technical or args.local_qwen or args.modal_qwen)
    if args.max_cases is None:
        args.max_cases = 30 if args.technical or args.modal_qwen else 8
    if not 1 <= args.max_cases <= 100:
        parser.error('--max-cases debe estar entre 1 y 100')
    if canonical_mode:
        if args.group is not None or args.timeout is not None:
            parser.error('Los modos canónicos no usan --group ni --timeout; use --ids o --case-deadline.')
        import asyncio
        import logging
        logging.disable(logging.CRITICAL)
        try:
            from canonical_run import run_canonical
            return asyncio.run(run_canonical(args))
        except Exception as exc:
            # SDK/settings/validation exceptions may embed private inputs. Never print them.
            parser.exit(2, f'Entrada o ejecución canónica rechazada ({type(exc).__name__}).\n')
    if any(value is not None and value is not False for value in
           (args.catalog_origin, args.catalog_sha256, args.gguf_sha256, args.rag_metadata,
            args.rag_context_stdin, args.rag_local_producer, args.review_socket, args.case_deadline)):
        parser.error('Las opciones de fijación canónica requieren --technical, --local-qwen o --modal-qwen.')
    args.group = args.group or 'ajuste'
    args.timeout = 900 if args.timeout is None else args.timeout
    if args.stub:
        if not (args.cases_file and args.snapshot_file and args.ids):
            parser.error('--stub requiere --cases-file versionado, --snapshot-file y --ids explícitos.')
        import asyncio
        from harness import run_stub
        try:
            return asyncio.run(run_stub(args))
        except (ValueError, OSError, KeyError, TypeError) as exc:
            # No incluir texto arbitrario del fixture, rutas o argumentos de errores.
            parser.error(f'Entrada incompatible con el harness ({type(exc).__name__}).')
    args.cases_file = args.cases_file or Path(__file__).with_name('cases.json')
    if args.replay:
        cases = {c['id']: c for c in json.loads(args.cases_file.read_text())['casos']}
        selected = set(args.ids.split(',')) if args.ids else None
        evaluated = 0
        for line in args.replay.read_text().splitlines():
            row = json.loads(line)
            case = cases.get(row.get('id'))
            if not case or 'respuesta' not in row or (selected and case['id'] not in selected):
                continue
            if args.group != 'todos' and case['grupo'] != args.group:
                continue
            print(json.dumps({'id': case['id'], **score(case, row['respuesta'], row.get('analisis', {}))}, ensure_ascii=False))
            evaluated += 1
            if evaluated >= args.max_cases:
                break
        if not evaluated:
            parser.error('No hay respuestas compatibles con los casos seleccionados')
        return
    sys.path.insert(0, str(Path.cwd()))
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    import django
    django.setup()
    from django.conf import settings
    if not 1 <= args.timeout <= 900:
        parser.error('--timeout debe estar entre 1 y 900')
    settings.AGENT_TIMEOUT_SECONDS = args.timeout
    from apps.agent.client import AgentClient
    from apps.agent.views import cached_public_snapshot
    from apps.agent.tasks import validate_result
    if args.snapshot_file:
        snapshot = json.loads(args.snapshot_file.read_text())
        serialized = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(',', ':'), default=str).encode()
        etag = '"' + hashlib.sha256(serialized).hexdigest() + '"'
    else:
        snapshot, etag = cached_public_snapshot()
    cases = json.loads(args.cases_file.read_text())['casos']
    selected = set(args.ids.split(',')) if args.ids else None
    cases = [c for c in cases if (args.group == 'todos' or c['grupo'] == args.group) and (not selected or c['id'] in selected)]
    if not cases:
        parser.error('No hay casos seleccionados')
    cases = cases[:args.max_cases]
    sessions = {}
    for case in cases:
        sessions.setdefault(case.get('sesion', case['id']), []).append(case)
    results = []
    unavailable = threading.Event()
    print(json.dumps({'modelo': args.model, 'digest': etag.strip('"'), 'casos': len(cases), 'grupo': args.group}), flush=True)

    def execute(group):
        previous_prompt = previous_topic = ''
        previous_state = None
        rows = []
        for case in group:
            if unavailable.is_set():
                rows.append({'id': case['id'], 'no_ejecutado': True, 'cumple_referencia': False})
                continue
            started = time.monotonic()
            row = {'id': case['id'], 'prompt': case['prompt'], 'modelo': args.model, 'tipo': case['tipo']}
            try:
                with AgentClient(args.model) as client:
                    payload = client.query(case['prompt'], snapshot, etag, previous_prompt, previous_topic,
                                           **({'previous_state': previous_state} if previous_state else {}))
                response, analysis = validate_result(payload, args.model, snapshot)
                if response['estado'] == 'error_sistema':
                    unavailable.set()
                counts = []
                for search in response['busquedas']:
                    pid = search['plataforma_id']
                    if pid is None:
                        continue
                    programs = {p['id'] for p in response['programas_seleccionados']}
                    journals = [j for j in snapshot['revistas'] if pid in j['plataformas'] and programs.intersection(j['programas'])]
                    for definition in snapshot['filtros']:
                        values = analysis.get('filtros_catalogo', {}).get(str(definition['id']))
                        if values and definition['clave'] == 'idioma':
                            journals = [j for j in journals if set(values).intersection(j['idiomas'])]
                    count = len({j['id'] for j in journals})
                    counts.append({'cantidad': count, 'correcto': f'Reúne {count} revista' in search['justificacion']})
                row.update(respuesta=response, analisis=analysis, conteos=counts, **score(case, response, analysis))
                previous_prompt, previous_topic = analysis.get('consulta_resuelta', case['prompt']), analysis.get('tema', '')
                previous_state = analysis.get('estado_consulta')
            except Exception as exc:
                row.update(error_tipo=type(exc).__name__, cumple_referencia=False)
                unavailable.set()
                # No imprimir excepciones, URLs, headers ni credenciales.
            row['segundos'] = round(time.monotonic() - started, 2)
            print(json.dumps(row, ensure_ascii=False), flush=True)
            rows.append(row)
        return rows

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for rows in pool.map(execute, sessions.values()):
            results.extend(rows)
    print(json.dumps({'resumen': {'total': len(results), 'cumplen': sum(r['cumple_referencia'] for r in results),
        'falsos_positivos_fuera_cobertura': sum(r.get('falso_positivo_fuera_cobertura', False) for r in results),
        'programas_improcedentes': sum(r.get('programas_improcedentes', 0) for r in results),
        'rechazos_innecesarios': sum(r.get('rechazo_innecesario', False) for r in results),
        'errores_sistema': sum(r.get('respuesta', {}).get('estado') == 'error_sistema' or 'error_tipo' in r for r in results),
        'no_ejecutados': sum(r.get('no_ejecutado', False) for r in results),
        'conteos_incorrectos': sum(not c['correcto'] for r in results for c in r.get('conteos', []))}}), flush=True)


if __name__ == '__main__':
    sys.exit(main())
