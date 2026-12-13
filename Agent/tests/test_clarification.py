"""Conversaciones reales del runtime con interpretación controlada, sin red."""
import asyncio
import json
import os
import runpy
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from biblioteca_agent.config import PROJECT_ROOT
from biblioteca_agent.contracts import QueryRequest, QueryState
from biblioteca_agent.request_context import analysis
from biblioteca_agent.runtime import AgentRuntime, Intent


class ClarificationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        env = patch.dict(os.environ, {'AGENT_CATALOG_SNAPSHOT': str(PROJECT_ROOT/'tests/fixtures/catalog.json'),
                                     'AGENT_BACKEND_SNAPSHOT_URL': ''})
        env.start()
        self.addCleanup(env.stop)
        self.runtime = AgentRuntime()
        self.runtime.classification_mode = 'stable'
        self.runtime.classify = AsyncMock()
        self.runtime.verify_relevance = AsyncMock(return_value=(set(), set()))
        self.calls = []
        handlers = {}
        async def script(name, args):
            self.calls.append(name)
            if name not in handlers:
                handlers[name] = runpy.run_path(str(PROJECT_ROOT/'scripts'/f'{name}.py'))['handler']
            return handlers[name](args)
        self.runtime.script = script

    async def turn(self, prompt, previous=None, question='', aspect='', topic=None, operation='auto', interpretations=None, requires=False):
        self.runtime.classify.return_value = Intent(tipo='buscar_literatura', tema=topic or prompt,
            idioma='es', aclaracion=question, aspecto_aclaracion=aspect, operacion=operation,
            interpretaciones=interpretations or [], requiere_aclaracion=requires)
        details = {}
        token = analysis.set(details)
        try:
            result = await self.runtime.run(QueryRequest(prompt=prompt, previous_state=previous))
        finally:
            analysis.reset(token)
        self.assertNotEqual(result['estado'], 'error_sistema', result)
        return result, details['estado_consulta'], details

    async def test_two_rounds_stop_before_catalog_verification(self):
        first, state, _ = await self.turn('Quiero investigar modelos.', question='¿Qué desea representar con los modelos?', aspect='objeto')
        self.assertEqual(first['busquedas'], [])
        second, next_state, _ = await self.turn('Modelos para analizar sistemas.', state,
            question='¿Qué tipo de sistema quiere analizar?', aspect='contexto')
        self.assertEqual(second['busquedas'], [])
        self.assertEqual(next_state['rondas_aclaracion'], 2)
        self.assertEqual(state['busqueda_id'], next_state['busqueda_id'])
        third, last, details = await self.turn('Todavía no tengo claro el tipo de sistema.', next_state,
            question='¿En qué contexto lo estudiará?', aspect='contexto')
        self.assertEqual(last['rondas_aclaracion'], 2)
        self.assertTrue(last['aclaracion_cerrada'])
        self.assertFalse(last['aclaracion_pendiente'])
        self.assertEqual(len(third['busquedas']), 1)
        self.assertIsNone(third['busquedas'][0]['plataforma_id'])
        self.assertNotIn('no tengo claro', third['busquedas'][0]['cadena'])
        self.assertFalse(details['aclaracion']['pregunta_emitida'])
        self.runtime.verify_relevance.assert_not_awaited()
        self.assertEqual(self.runtime.classify.await_count, 2)
        self.assertNotIn('get_platforms_related_to_programs', self.calls)
        self.assertNotIn('build_search_query', self.calls)

    async def test_refusal_keeps_topic_without_spending_another_round(self):
        _, state, _ = await self.turn('Estudios de operaciones', question='¿Qué operaciones desea estudiar?', aspect='sentido')
        response, state, _ = await self.turn('No quiero precisar más; muéstrame opciones generales.', state,
            question='¿En qué disciplina?', aspect='contexto', operation='nueva')
        self.assertEqual(state['rondas_aclaracion'], 1)
        self.assertTrue(state['aclaracion_cerrada'])
        self.assertEqual(response['busquedas'][0]['cadena'], 'operaciones')
        self.runtime.verify_relevance.assert_not_awaited()

    async def test_followup_preserves_topic_destination_filters_and_negation(self):
        _, state, _ = await self.turn('Modelos sin datos personales para Ingeniería de Sistemas en español',
            topic='modelos sin datos personales', question='¿Qué desea modelar?', aspect='objeto')
        response, resolved, _ = await self.turn('La movilidad urbana', state, topic='movilidad urbana', operation='refinar')
        self.assertIn('modelos sin datos personales', resolved['tema'])
        self.assertIn('movilidad urbana', resolved['tema'])
        self.assertEqual(resolved['programas'], [12])
        self.assertEqual(resolved['filtros'], state['filtros'])
        self.assertEqual(resolved['rondas_aclaracion'], 1)
        self.assertFalse(resolved['aclaracion_pendiente'])
        self.assertEqual(resolved['busqueda_id'], state['busqueda_id'])
        self.assertIn('sin datos personales', response['busquedas'][0]['cadena'])

    async def test_new_topic_resets_questions_and_constraints(self):
        _, state, _ = await self.turn('Modelos para Ingeniería de Sistemas en inglés', question='¿Qué modelos?', aspect='sentido')
        _, new, _ = await self.turn('Ahora investigo fermentación microbiana.', state,
            topic='fermentación microbiana', operation='nueva')
        self.assertNotEqual(new['busqueda_id'], state['busqueda_id'])
        self.assertEqual(new['rondas_aclaracion'], 0)
        self.assertEqual(new['programas'], [])
        self.assertEqual(new['filtros'], [])
        self.assertEqual(new['preguntas_realizadas'], [])

    async def test_repeated_question_or_aspect_never_reaches_user_again(self):
        _, state, _ = await self.turn('Investigo modelos', question='¿Qué objeto desea modelar?', aspect='objeto')
        response, state, _ = await self.turn('No sé', state,
            question='¿Qué desea representar con el modelo?', aspect='objeto')
        self.assertEqual(state['rondas_aclaracion'], 1)
        self.assertTrue(state['aclaracion_cerrada'])
        self.assertNotIn('?', response['mensaje'])
        self.assertEqual(state['tema'], 'modelos')

    async def test_brief_clear_topic_and_missing_coverage_do_not_cause_questions(self):
        for topic in ['Fermentación', 'Producción de bioplásticos mediante fermentación microbiana']:
            response, state, _ = await self.turn(topic)
            self.assertEqual(state['rondas_aclaracion'], 0)
            self.assertFalse(state['aclaracion_pendiente'])
            self.assertTrue(response['busquedas'])
        self.assertEqual(self.runtime.verify_relevance.await_count, 2)

    async def test_catalog_change_drops_ids_but_does_not_reset_question_budget(self):
        _, state, _ = await self.turn('Investigo modelos para Ingeniería de Sistemas en inglés',
            question='¿Qué objeto?', aspect='objeto')
        state['catalog_digest'] = 'a'*64
        _, new, _ = await self.turn('Sistemas urbanos', state,
            question='¿Con qué finalidad?', aspect='proposito')
        self.assertEqual(new['rondas_aclaracion'], 2)
        self.assertEqual(new['busqueda_id'], state['busqueda_id'])
        self.assertEqual(new['programas'], [])
        self.assertEqual(new['filtros'], [])

    async def test_request_local_state_is_independent_under_concurrency(self):
        a = QueryState(tema='modelos', rondas_aclaracion=1, preguntas_realizadas=['¿Qué objeto?'], aspectos_preguntados=['objeto'])
        b = QueryState(tema='operaciones')
        async def request(state, question, aspect):
            details = {}
            token = analysis.set(details)
            try:
                await self.runtime.clarification_result(state, question, [], aspect)
                return details['estado_consulta']
            finally:
                analysis.reset(token)
        first, second = await asyncio.gather(request(a, '¿Con qué finalidad?', 'proposito'), request(b, '¿En qué sentido?', 'sentido'))
        self.assertEqual(first['rondas_aclaracion'], 2)
        self.assertEqual(second['rondas_aclaracion'], 1)
        self.assertNotEqual(first['busqueda_id'], second['busqueda_id'])
        self.assertNotIn('¿Qué objeto?', second['preguntas_realizadas'])
        json.dumps([first, second])  # Identificador y estado aptos para HTTP.

    async def test_legacy_state_remains_accepted(self):
        old = {'version': 1, 'tema': 'fermentación microbiana'}
        _, state, _ = await self.turn('Solo en español', old, operation='filtros')
        self.assertEqual(state['tema'], 'fermentacion microbiana')
        self.assertEqual(state['rondas_aclaracion'], 0)

    async def test_filter_change_does_not_resolve_pending_ambiguity(self):
        _, state, _ = await self.turn('Investigo modelos', question='¿Qué objeto desea modelar?', aspect='objeto')
        response, state, _ = await self.turn('Solo en español', state, operation='filtros')
        self.assertTrue(state['aclaracion_cerrada'])
        self.assertEqual(state['tema'], 'modelos')
        self.assertTrue(state['filtros'])
        self.assertTrue(response['filtros_no_aplicados'])
        self.runtime.verify_relevance.assert_not_awaited()

    async def test_disciplinary_doubt_does_not_reopen_resolved_search(self):
        _, state, _ = await self.turn('Investigo modelos', question='¿Qué objeto desea modelar?', aspect='objeto')
        state.update(rondas_aclaracion=2, preguntas_realizadas=['¿Qué objeto?', '¿Qué aplicación?'],
                     aspectos_preguntados=['objeto', 'proposito'])
        async def verification(*args):
            analysis.get()['aclaracion_disciplinar'] = '¿En qué sentido desea estudiarlo?'
            return set(), set()
        self.runtime.verify_relevance.side_effect = verification
        response, last, details = await self.turn('La movilidad urbana', state, operation='refinar')
        self.assertFalse(last['aclaracion_pendiente'])
        self.assertEqual(last['rondas_aclaracion'], 2)
        self.assertEqual(details['omision_plataformas'], 'lectura_disciplinar_no_concluyente')
        self.assertEqual(response['estado'], 'ok')
        self.assertTrue(response['busquedas'])

    async def test_uncertainty_is_not_new_topic_even_if_classifier_calls_it_new(self):
        _, state, _ = await self.turn('Investigo modelos', question='¿Qué objeto?', aspect='objeto')
        _, last, _ = await self.turn('No sé', state, operation='nueva')
        self.assertEqual(last['busqueda_id'], state['busqueda_id'])
        self.assertEqual(last['tema'], 'modelos')
        self.runtime.verify_relevance.assert_not_awaited()

    async def test_technical_symbols_in_reply_are_not_lost(self):
        _, state, _ = await self.turn('Modelos de concurrencia sin datos personales',
            question='¿En qué lenguaje de programación?', aspect='contexto')
        _, state, _ = await self.turn('C++', state, topic='modelos de concurrencia en C++', operation='refinar')
        self.assertIn('c++', state['tema'])
        self.assertIn('sin datos personales', state['tema'])

    async def test_closed_cycle_does_not_restart_on_filter_update(self):
        _, state, _ = await self.turn('Investigo modelos', question='¿Qué objeto?', aspect='objeto')
        _, state, _ = await self.turn('No quiero precisar más', state)
        response, state, _ = await self.turn('Solo en inglés', state, operation='filtros')
        self.assertTrue(state['aclaracion_cerrada'])
        self.assertEqual(state['rondas_aclaracion'], 1)
        self.assertTrue(response['busquedas'])
        self.runtime.verify_relevance.assert_not_awaited()

    async def test_missing_material_information_remains_unresolved_without_a_third_question(self):
        state = QueryState(tema='modelos para analizar sistemas', rondas_aclaracion=2,
            aclaracion_pendiente=True, preguntas_realizadas=['¿Qué objeto?', '¿Con qué aplicación?'],
            aspectos_preguntados=['objeto', 'proposito']).model_dump(mode='json')
        response, last, details = await self.turn('Aún estoy explorando las posibilidades', state,
            requires=True, operation='refinar')
        self.assertEqual(last['rondas_aclaracion'], 2)
        self.assertTrue(last['aclaracion_cerrada'])
        self.assertTrue(response['busquedas'])
        self.assertNotIn('?', response['mensaje'])
        self.runtime.verify_relevance.assert_not_awaited()

    async def test_classifier_cannot_silently_default_a_missing_sufficiency_decision(self):
        runtime = AgentRuntime()
        response = SimpleNamespace(choices=[SimpleNamespace(finish_reason='tool_calls',
            message=SimpleNamespace(tool_calls=[SimpleNamespace(function=SimpleNamespace(
                name='classify_intent', arguments=json.dumps({'tipo': 'buscar_literatura', 'tema': 'modelos', 'idioma': 'es'})))]))])
        runtime.completion = AsyncMock(return_value=response)
        with self.assertRaises(ValueError):
            await runtime.classify('Investigo modelos', {})
        self.assertEqual(runtime.completion.await_count, 2)

    async def test_closed_cycle_and_uncertain_reply_preserve_state_without_inference(self):
        _, state, _ = await self.turn('Investigo modelos', question='¿Qué objeto?', aspect='objeto')
        _, state, _ = await self.turn('No quiero precisar más', state)
        calls = self.runtime.classify.await_count
        response, last, details = await self.turn('No sé', state, operation='nueva')
        self.assertEqual(self.runtime.classify.await_count, calls)
        self.assertEqual(last['busqueda_id'], state['busqueda_id'])
        self.assertTrue(last['aclaracion_cerrada'])
        self.assertTrue(details['clasificacion_omitida'])
        self.assertTrue(response['busquedas'])

    async def test_partial_answer_allows_specific_followup_on_same_aspect(self):
        _, state, _ = await self.turn('Investigo modelos', question='¿Qué objeto desea modelar?', aspect='objeto')
        response, state, _ = await self.turn('Sistemas urbanos', state,
            question='¿Qué tipo de sistemas urbanos quiere estudiar?', aspect='objeto', operation='refinar')
        self.assertEqual(state['rondas_aclaracion'], 2)
        self.assertTrue(state['aclaracion_pendiente'])
        self.assertEqual(response['busquedas'], [])
        self.assertEqual(len(state['temas_preguntados']), 2)
        self.runtime.verify_relevance.assert_not_awaited()

    async def test_autonomous_query_resets_pending_cycle_even_with_auto_operation(self):
        _, state, _ = await self.turn('Investigo modelos', question='¿Qué objeto desea modelar?', aspect='objeto')
        _, fresh, _ = await self.turn('Ahora investigo fermentación microbiana', state,
            topic='fermentación microbiana', operation='auto')
        self.assertNotEqual(fresh['busqueda_id'], state['busqueda_id'])
        self.assertEqual(fresh['rondas_aclaracion'], 0)
        self.assertNotIn('modelos', fresh['tema'])
