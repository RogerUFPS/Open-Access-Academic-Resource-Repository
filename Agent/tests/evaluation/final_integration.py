"""Integración real sobre una base desechable; ejecutar desde Backend.

Ejecuta las vistas DRF y process_turn directamente: no requiere RabbitMQ, pero
sí PostgreSQL migrado, E5 y la API con llama.cpp. No sustituye la inferencia.
Guarda el payload antes de validarlo, incluso si después falla una aserción.
Nunca ejecutar sobre datos de usuarios: crea conversaciones de prueba.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
import time
import uuid
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', required=True)
    parser.add_argument('--database-name', required=True, help='Confirmar el nombre exacto de la base temporal.')
    parser.add_argument('--output', required=True, type=Path, help='JSONL privado; contiene análisis y estado.')
    parser.add_argument('--clarification', action='store_true', help='Añadir tres turnos ambiguos con inferencia real.')
    parser.add_argument('--skip-search', action='store_true', help='Ejecutar catálogo y aclaraciones sin repetir una búsqueda ya verificada.')
    args = parser.parse_args()
    sys.path.insert(0, str(Path.cwd()))
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    import django
    django.setup()
    from django.conf import settings
    from django.core.serializers.json import DjangoJSONEncoder
    from django.test import override_settings
    from rest_framework.test import APIClient
    from apps.agent.client import AgentClient
    from apps.agent.models import ChatTurn
    from apps.agent.rag_models import RagEmbedding, RagExample, RagReviewEvent, RagRevision
    from apps.agent.tasks import process_turn
    from apps.agent.views import cached_public_snapshot

    if settings.DATABASES['default']['NAME'] != args.database_name:
        parser.error('La base configurada no coincide con la base temporal confirmada.')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Evitar concatenar resultados de ejecuciones distintas o borrar evidencia.
    output = args.output.open('x', encoding='utf-8')

    def record(row):
        output.write(json.dumps(row, ensure_ascii=False, cls=DjangoJSONEncoder) + '\n')
        output.flush()

    original_query = AgentClient.query

    def observed_query(client, *positional, **kwargs):
        started = time.monotonic()
        payload = original_query(client, *positional, **kwargs)
        record({'evento': 'respuesta_cruda', 'prompt': positional[0],
                'segundos_cliente': round(time.monotonic() - started, 3), 'payload': payload})
        return payload

    snapshot, _ = cached_public_snapshot()
    platforms = {p['id']: p for p in snapshot['plataformas']}
    def rag_counts():
        return {model.__name__: model.objects.count()
                for model in (RagExample, RagRevision, RagEmbedding, RagReviewEvent)}
    initial_rag = rag_counts()
    record({'evento': 'inicio', 'catalogo': {k: len(snapshot[k]) for k in
            ('programas', 'areas', 'revistas', 'plataformas')}, 'rag': initial_rag})
    with override_settings(ALLOWED_HOSTS=[*settings.ALLOWED_HOSTS, 'testserver']), \
            patch('apps.agent.chat_views.enqueue_turn'), \
            patch.object(AgentClient, 'query', observed_query):
        browser = APIClient()

        def conversation():
            created = browser.post('/api/agent/chat/conversations/', {}, format='json')
            assert created.status_code == 201, created.status_code
            return (f"/api/agent/chat/conversations/{created.data['id']}/messages/",
                    created.data['access_token'])

        def turn(chat, label, prompt, expected):
            url, token = chat
            started = time.monotonic()
            accepted = browser.post(url, {'prompt': prompt, 'client_message_id': str(uuid.uuid4())},
                                    format='json', HTTP_X_CHAT_TOKEN=token)
            assert accepted.status_code == 202, accepted.status_code
            process_turn.run(str(accepted.data['id']))
            saved = ChatTurn.objects.get(pk=accepted.data['id'])
            record({'evento': 'turno_persistido', 'caso': label,
                    'segundos': round(time.monotonic() - started, 3), 'estado': saved.status,
                    'respuesta': saved.response, 'analisis': saved.analysis})
            assert saved.status == 'completed', saved.response
            assert saved.response['estado'] == expected, saved.response
            assert all(n <= 3 for n in Counter(s['plataforma_id'] for s in saved.response['busquedas']).values())
            history = browser.get(url, HTTP_X_CHAT_TOKEN=token)
            assert history.status_code == 200
            assert 'estado_consulta' not in json.dumps(history.data, cls=DjangoJSONEncoder)
            print(json.dumps({'caso': label, 'estado': expected,
                              'segundos': round(time.monotonic() - started, 3),
                              'inferencias': saved.analysis.get('numero_inferencias', 0)}, ensure_ascii=False), flush=True)
            return saved

        chat = conversation()
        if not args.skip_search:
            first = turn(chat, 'bioplasticos',
                         'Investigo producción de bioplásticos mediante fermentación microbiana para Ingeniería Biotecnológica.', 'ok')
            state = first.analysis['estado_consulta']
            assert state['rondas_aclaracion'] == 0
            stages = {r['etapa'] for r in first.analysis.get('inferencias', []) if r.get('completada')}
            assert {'intencion', 'interpretacion_disciplinar'} <= stages, stages
            for search in first.response['busquedas']:
                chain = search['cadena']
                assert 'produccion' in chain and 'bioplastic' in chain and 'fermentacion' in chain, chain
                assert not any(term in chain for term in ('biodegradacion', 'glucosa', 'bacteriana')), chain
                if search['plataforma_id'] is not None:
                    syntax = platforms[search['plataforma_id']]['valid_sintaxis']
                    if not syntax.get('parenthesis'):
                        assert '(' not in chain and ')' not in chain, chain
                    if 'OR' not in syntax.get('booleans', []):
                        assert ' OR ' not in chain, chain
            for label, prompt, language in (('filtro_es', 'Solo en español', 'es'),
                                            ('filtro_en', 'Solo en inglés', 'en')):
                follow = turn(chat, label, prompt, 'ok')
                current = follow.analysis['estado_consulta']
                assert current['busqueda_id'] == state['busqueda_id']
                assert current['tema'] == state['tema'] and current['idioma'] == 'es'
                assert not follow.analysis.get('inferencias'), follow.analysis
                assert follow.analysis['verificacion_reutilizada']
                assert any(language in f['valor'] for f in current['filtros']), current

        other = conversation()
        assert browser.get(chat[0], HTTP_X_CHAT_TOKEN=other[1]).status_code == 404
        assert browser.get(other[0], HTTP_X_CHAT_TOKEN=chat[1]).status_code == 404
        inventory = turn(other, 'catalogo', '¿Cuántos programas académicos hay en el catálogo?', 'informacion_catalogo')
        assert f"{len(snapshot['programas'])} programas" in inventory.response['mensaje'], inventory.response

        if args.clarification:
            ambiguous = conversation()
            previous = None
            for index, prompt in enumerate(('Quiero investigar modelos.', 'Modelos para analizar sistemas.',
                                            'Todavía no tengo claro el tipo de sistema.')):
                url, token = ambiguous
                started = time.monotonic()
                accepted = browser.post(url, {'prompt': prompt, 'client_message_id': str(uuid.uuid4())},
                                        format='json', HTTP_X_CHAT_TOKEN=token)
                assert accepted.status_code == 202
                process_turn.run(str(accepted.data['id']))
                saved = ChatTurn.objects.get(pk=accepted.data['id'])
                record({'evento': 'aclaracion', 'turno': index + 1,
                        'segundos': round(time.monotonic() - started, 3),
                        'respuesta': saved.response, 'analisis': saved.analysis})
                assert saved.status == 'completed', saved.response
                current = saved.analysis['estado_consulta']
                assert current['rondas_aclaracion'] <= 2
                assert len(current['preguntas_realizadas']) <= 2
                if current['aclaracion_pendiente']:
                    assert not saved.response['busquedas']
                    assert all(r['etapa'] != 'interpretacion_disciplinar'
                               for r in saved.analysis.get('inferencias', []))
                if previous:
                    assert current['busqueda_id'] == previous['busqueda_id']
                previous = current
                print(json.dumps({'caso': f'aclaracion_{index + 1}',
                                  'rondas': current['rondas_aclaracion'],
                                  'segundos': round(time.monotonic() - started, 3)}, ensure_ascii=False), flush=True)
            assert previous['aclaracion_cerrada'], previous
        assert rag_counts() == initial_rag, 'Las conversaciones modificaron el corpus supervisado.'
        record({'evento': 'final', 'resultado': 'ok', 'aclaracion_real': args.clarification,
                'busqueda_real': not args.skip_search, 'rag_sin_cambios': initial_rag})
        print('INTEGRACIÓN REAL COMPLETADA', flush=True)
    output.close()


if __name__ == '__main__':
    main()
