"""Prueba explícita HTTP con inferencia real; no persiste conversaciones.

Uso: python tests/smoke_cpu.py --base-url http://127.0.0.1:8001
La clave se lee de AGENT_API_KEY. El catálogo se sincroniza por hash como Backend.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from biblioteca_agent.contracts import RecommendationResponse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://agent-api:8000')
    parser.add_argument('--snapshot-file', type=Path, default=Path(__file__).parent / 'fixtures/catalog.json')
    parser.add_argument('--timeout', type=int, default=5400)
    args = parser.parse_args()

    def call(method, path, body=None, authenticated=True):
        headers = {'Content-Type': 'application/json'}
        if authenticated:
            headers['X-API-Key'] = os.environ.get('AGENT_API_KEY', '')
        request = Request(args.base_url.rstrip('/') + path, method=method, headers=headers,
                          data=None if body is None else json.dumps(body, ensure_ascii=False).encode())
        with urlopen(request, timeout=args.timeout) as response:
            return json.load(response)

    assert call('GET', '/health')['status'] == 'healthy'
    assert call('GET', '/ready')['status'] == 'ready'
    models = call('GET', '/v1/models')
    assert models['provider'] == 'llama.cpp', models
    if os.environ.get('AGENT_API_KEY'):
        try:
            call('GET', '/v1/models', authenticated=False)
        except HTTPError as exc:
            assert exc.code == 401, exc
        else:
            raise AssertionError('La API privada aceptó una consulta sin clave')
    snapshot = json.loads(args.snapshot_file.read_text())
    serialized = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    digest = hashlib.sha256(serialized).hexdigest()
    assert call('POST', '/v1/catalog/snapshots', {'digest': digest, 'snapshot': snapshot})['available']
    model = models['modelo_predeterminado']
    previous = {}
    cases = [
        ('literatura', 'Necesito artículos sobre inteligencia artificial aplicada a la educación', 'ok'),
        ('seguimiento', 'Solo en español', 'ok'),
        ('catalogo', '¿Cuántos programas académicos hay en el catálogo?', 'informacion_catalogo'),
        ('fuera_de_tema', 'Dame una receta de pastel de chocolate', 'fuera_de_tema'),
    ]
    for label, prompt, expected in cases:
        started = time.monotonic()
        body = {'prompt': prompt, 'model_name': model, 'catalog_digest': digest, 'return_analysis': True}
        if label == 'seguimiento':
            body.update(previous)
        result = call('POST', '/v1/query', body)
        response = RecommendationResponse.model_validate(result['respuesta'])
        print(json.dumps({'caso': label, 'segundos': round(time.monotonic() - started, 2),
                          **result}, ensure_ascii=False), flush=True)
        assert response.estado == expected, (label, response.estado, expected)
        if label == 'literatura':
            stages = {row['etapa'] for row in result['analisis'].get('inferencias', []) if row.get('completada')}
            assert {'intencion', 'interpretacion_disciplinar'} <= stages, stages
            previous = {'previous_prompt': prompt, 'previous_topic': result['analisis']['estado_consulta']['tema'],
                        'previous_state': result['analisis']['estado_consulta']}
        if label == 'seguimiento':
            assert not result['analisis'].get('inferencias'), 'El cambio de filtro volvió a interpretar el tema'
    print(json.dumps({'resultado': 'ok', 'casos': len(cases), 'modelo': model}), flush=True)


if __name__ == '__main__':
    main()
