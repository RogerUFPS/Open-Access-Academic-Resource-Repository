"""Prueba real del cliente Backend, sin DB ni persistencia de conversaciones.

python /validation/smoke_backend_cpu.py /catalog.json [--cases-file ARCHIVO]
AGENT_URL y AGENT_API_KEY identifican el servicio CPU privado.
Los errores se registran por caso; el proceso termina con código 1 si hay fallos.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path.cwd()))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot_file', type=Path)
    parser.add_argument('--cases-file', type=Path, default=Path(__file__).parent / 'evaluation/cpu_cases.json')
    parser.add_argument('--timeout', type=int, default=28800)
    args = parser.parse_args()
    import django
    django.setup()
    from django.conf import settings
    from apps.agent.client import AgentClient
    from apps.agent.tasks import validate_result
    import httpx

    settings.AGENT_SERVICE_API_KEY = os.environ['AGENT_API_KEY']
    settings.AGENT_TIMEOUT_SECONDS = args.timeout
    with AgentClient('qwen') as client:
        client.verify()
        assert client.call('GET', '/health')['status'] == 'healthy'
        assert client.call('GET', '/ready')['status'] == 'ready'
        assert client.call('GET', '/health/details')['provider'] == 'llama.cpp'
    with httpx.Client(base_url=settings.AGENT_URL, timeout=15, trust_env=False) as unauthenticated:
        assert unauthenticated.get('/v1/models').status_code == 401
    snapshot = json.loads(args.snapshot_file.read_text())
    raw = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    digest = hashlib.sha256(raw).hexdigest()
    etag = '"' + digest + '"'
    cases = json.loads(args.cases_file.read_text())
    print(json.dumps({'evento': 'inicio', 'catalog_digest': digest, 'casos': len(cases),
                      'conteos': {k: len(snapshot[k]) for k in ('programas','areas','revistas','plataformas')},
                      'autenticacion': 'ok', 'provider': 'llama.cpp'}), flush=True)
    states = {}
    failures = 0
    for case in cases:
        started = time.monotonic()
        row = {'caso': case['id'], 'prompt': case['prompt'], 'estado_esperado': case['estado_esperado']}
        try:
            follow = case.get('seguir')
            if follow and follow not in states:
                raise ValueError('El turno anterior no produjo estado reutilizable')
            with AgentClient('qwen') as client:
                payload = client.query(case['prompt'], snapshot, etag, **states.get(follow, {}))
            response, analysis = validate_result(payload, 'qwen', snapshot)
            row.update(respuesta=response, analisis=analysis, contrato_valido=True,
                       cumple_estado=response['estado'] == case['estado_esperado'])
            if 'estado_consulta' in analysis:
                states[case['id']] = {'previous_prompt': case['prompt'],
                    'previous_topic': analysis['estado_consulta']['tema'], 'previous_state': analysis['estado_consulta']}
            if follow:
                row['sin_reinterpretacion'] = not analysis.get('inferencias')
            row['correcto'] = row['cumple_estado'] and row.get('sin_reinterpretacion', True)
            # Requiere las dos llamadas estructuradas para demostrar inferencia real.
            if case['id'] == 'literatura':
                stages = {r['etapa'] for r in analysis.get('inferencias', []) if r.get('completada')}
                row['funciones_verificadas'] = {'intencion', 'interpretacion_disciplinar'} <= stages
                row['correcto'] &= row['funciones_verificadas']
        except Exception as exc:
            # No serializar mensajes de red ni headers con credenciales.
            row.update(correcto=False, error=type(exc).__name__)
        row['segundos'] = round(time.monotonic() - started, 3)
        failures += not row['correcto']
        print(json.dumps(row, ensure_ascii=False), flush=True)
    print(json.dumps({'resultado': 'ok' if not failures else 'fallos', 'cliente': 'Backend',
                      'casos': len(cases), 'fallos': failures}), flush=True)
    return int(bool(failures))


if __name__ == '__main__':
    sys.exit(main())
