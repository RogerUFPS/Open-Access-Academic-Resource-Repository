"""Regresiones CPU: reglas reales, clasificador/verificador controlados, sin red."""
import json
import os
from pathlib import Path
import runpy
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from biblioteca_agent.config import PROJECT_ROOT
from biblioteca_agent.contracts import QueryRequest
from biblioteca_agent.filters import extract_filters
from biblioteca_agent.interpretation import program_mentions, conserved_topic
from biblioteca_agent.request_context import analysis, tool_cache
from biblioteca_agent.runtime import AgentRuntime, Intent
from biblioteca_agent.search import build_topic_query
from biblioteca_agent.text import query_text
from test_rag_context import EXAMPLE


CATALOG = json.loads((PROJECT_ROOT / 'tests/fixtures/catalog.json').read_text())


class InterpretationTests(unittest.TestCase):
    def test_metadata_is_removed_without_losing_enye_in_topic(self):
        claims = extract_filters('Artículos en español sobre salud de niños', CATALOG['filtros'])
        self.assertEqual(conserved_topic('Artículos en español sobre salud de niños', 'salud de niños', [], claims), 'salud de niños')

    def test_population_and_negated_program_are_not_destinations(self):
        for prompt, role in [
            ('ansiedad en estudiantes de Ingeniería de Sistemas', 'poblacion'),
            ('IA, no para Ingeniería de Sistemas', 'excluido'),
            ('IA para Ingeniería de Sistemas', 'destinatario'),
            ('Ingeniería de Sistemas: IA', 'destinatario'),
        ]:
            self.assertEqual(program_mentions(prompt, CATALOG['programas'])[0]['rol'], role)

    def test_partial_topic_cannot_drop_population_or_constraint(self):
        source = 'Busco inteligencia artificial para detectar cáncer en niños sin datos personales'
        topic = conserved_topic(source, 'inteligencia artificial', CATALOG['programas'], [])
        self.assertEqual(topic, 'inteligencia artificial para detectar cancer en niños sin datos personales')

    def test_search_preserves_scientific_symbols_and_enye(self):
        self.assertEqual(query_text('C++ y C# sobre COVID-19 en niños de un año'),
                         'c++ y c# sobre covid-19 en niños de un año')

    def test_language_list_with_commas_keeps_every_value(self):
        claims = extract_filters('Artículos en español, inglés y portugués', CATALOG['filtros'])
        self.assertEqual([c.valor for c in claims if c.id == 1], [['es'], ['en'], ['pt']])

    def test_preposition_after_language_does_not_become_english(self):
        claims = extract_filters('Artículos en español en computación', CATALOG['filtros'])
        self.assertEqual([c.valor for c in claims if c.id == 1], [['es']])

    def test_exclusions_never_become_positive_language(self):
        for prompt in ['Artículos que no estén en inglés', 'Artículos sin inglés', 'Articles not in English']:
            claims = extract_filters(prompt, CATALOG['filtros'])
            language = [c for c in claims if c.id == 1]
            self.assertTrue(language, prompt)
            self.assertTrue(all(c.operador == 'excluir' for c in language))

    def test_portuguese_document_type(self):
        claims = extract_filters('Artigos em português sobre inteligência artificial', CATALOG['filtros'])
        self.assertEqual({c.id for c in claims}, {1, 2})

    def test_alternatives_and_negation_are_not_and(self):
        syntax = {'operadores': {'AND': True, 'OR': True}, 'parentesis': True}
        self.assertEqual(build_topic_query('ansiedad o depresión', ['ansiedad', 'depresión'], [], syntax), '(ansiedad OR depresion)')
        syntax['operadores']['OR'] = False
        self.assertEqual(build_topic_query('ansiedad o depresión', ['ansiedad', 'depresión'], [], syntax), 'ansiedad o depresion')
        self.assertEqual(build_topic_query('aprendizaje sin datos personales', ['aprendizaje', 'datos personales'], [], syntax), 'aprendizaje sin datos personales')


class FlowRegressionTests(unittest.IsolatedAsyncioTestCase):
    async def test_tool_cache_is_scoped_and_does_not_share_mutable_results(self):
        cache_token = tool_cache.set({})
        try:
            with patch('biblioteca_agent.runtime.run_script', return_value={'programas': [{'id': 12}]}) as execute:
                first = await AgentRuntime.script(self.runtime, 'get_academic_programs', {})
                first['programas'].clear()
                second = await AgentRuntime.script(self.runtime, 'get_academic_programs', {})
                self.assertEqual(second, {'programas': [{'id': 12}]})
                self.assertEqual(execute.call_count, 1)
        finally:
            tool_cache.reset(cache_token)
        self.assertIsNone(tool_cache.get())

    async def asyncSetUp(self):
        self.environment = patch.dict(os.environ, {'AGENT_CATALOG_SNAPSHOT': str(PROJECT_ROOT / 'tests/fixtures/catalog.json'), 'AGENT_BACKEND_SNAPSHOT_URL': ''})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.runtime = AgentRuntime()
        self.runtime.classification_mode = 'stable'
        self.runtime.classify = AsyncMock(return_value=Intent(tipo='buscar_literatura', tema='inteligencia artificial', idioma='es'))
        self.runtime.verify_relevance = AsyncMock(return_value=({7}, {12, 31}))
        self.executed = []
        # Ejecutar los handlers de producción; el contrato subprocess tiene su
        # propia batería. No simular las relaciones ni la construcción de cadenas.
        handlers = {}
        async def script(name, args):
            self.executed.append((name, args))
            if name not in handlers:
                handlers[name] = runpy.run_path(str(PROJECT_ROOT / 'scripts' / (name + '.py')))['handler']
            return handlers[name](args)
        self.runtime.script = script

    async def query(self, prompt, **kwargs):
        details = {}
        token = analysis.set(details)
        try:
            response = await self.runtime.run(QueryRequest(prompt=prompt, **kwargs))
            self.assertNotEqual(response['estado'], 'error_sistema', response)
            return response, details
        finally:
            analysis.reset(token)

    async def test_filter_followup_reuses_verdict_but_new_topic_does_not(self):
        _, first = await self.query('Busco aprendizaje automático')
        _, second = await self.query('Solo en español', previous_state=first['estado_consulta'])
        self.assertTrue(second['verificacion_reutilizada'])
        self.assertEqual(self.runtime.verify_relevance.await_count, 1)
        await self.query('Busco algoritmos concurrentes')
        self.assertEqual(self.runtime.verify_relevance.await_count, 2)

    async def test_unverified_destination_keeps_the_general_strategy(self):
        self.runtime.verify_relevance.return_value = (set(), set())
        response, details = await self.query('Inteligencia artificial para Ingeniería de Sistemas')
        self.assertEqual(response['estado'], 'ok')
        self.assertEqual(details['estado_consulta']['programas'], [12])
        self.assertTrue(all(row['plataforma_id'] is None for row in response['busquedas']))
        self.assertEqual(response['programas_seleccionados'], [])

    async def test_initial_clarification_names_and_preserves_explicit_destination(self):
        self.runtime.classify.return_value.aclaracion = '¿Qué aplicación desea investigar?'
        response, details = await self.query('Inteligencia artificial para Ingeniería de Sistemas')
        self.assertIn('ingeniería de sistemas', response['mensaje'].lower())
        self.assertEqual(details['estado_consulta']['programas'], [12])
        self.assertIn('aplicación', response['mensaje'])
        self.assertNotIn('población', response['mensaje'])
        self.runtime.verify_relevance.assert_not_awaited()

    async def test_recommendation_uses_only_its_examples_and_preserves_topic(self):
        prompt = "Inteligencia artificial generativa para estudiantes universitarios"
        self.runtime.classify.return_value.tema = prompt
        self.runtime.classify.return_value.conceptos = ["inteligencia artificial generativa", "universitarios"]
        self.runtime.completion = AsyncMock(return_value=SimpleNamespace(choices=[
            SimpleNamespace(finish_reason="tool_calls", message=SimpleNamespace(tool_calls=[
                SimpleNamespace(function=SimpleNamespace(name="mapa_conceptos", arguments='{"conceptos":[]}')),
            ])),
        ]))
        example = {**EXAMPLE, "stage": "recommendation", "respuesta": {"mapa_conceptos": {"conceptos": []}}}
        response, details = await self.query(prompt, rag_examples=[
            EXAMPLE, example, {**EXAMPLE, "stage": "abstention"},
        ])
        self.assertEqual(response["estado"], "ok")
        platform_queries = {search["cadena"] for search in response["busquedas"] if search["plataforma_id"] is not None}
        self.assertEqual(platform_queries, {"inteligencia artificial generativa AND estudiantes universitarios"})
        self.assertEqual([row["stage"] for row in details["rag"]], ["clarification", "recommendation"])
        call = self.runtime.completion.await_args_list[0]
        self.assertEqual(call.args[0], "mapa_conceptos")
        evidence = json.loads(call.kwargs["messages"][1]["content"])
        self.assertEqual([item["tema"] for item in evidence["ejemplos"]], [example["prompt"]])

    async def test_abstention_uses_phase_examples_and_falls_back_on_invalid_choice(self):
        self.runtime.classify.return_value = Intent(tipo="fuera_de_tema", tema="receta de cocina", idioma="es")
        examples = [EXAMPLE, {**EXAMPLE, "stage": "abstention"}]
        for option, expected_text in [("redirigir", "¿Qué tema"), ("inválida", "no corresponde")]:
            with self.subTest(option=option):
                self.runtime.completion = AsyncMock(return_value=SimpleNamespace(choices=[
                    SimpleNamespace(finish_reason="tool_calls", message=SimpleNamespace(tool_calls=[
                        SimpleNamespace(function=SimpleNamespace(name="choose_option", arguments=json.dumps({"option": option}))),
                    ])),
                ]))
                response, details = await self.query("Dame una receta de cocina", rag_examples=examples)
                self.assertEqual(response["estado"], "fuera_de_tema")
                self.assertEqual(response["busquedas"], [])
                self.assertIn(expected_text, response["mensaje"])
                self.assertEqual([row["stage"] for row in details["rag"]], ["clarification", "abstention"])
                call = self.runtime.completion.await_args
                self.assertEqual(call.args[0], "abstention")
                evidence = json.loads(call.kwargs["messages"][1]["content"])
                self.assertEqual([example["stage"] for example in evidence["rag"]], ["abstention"])

    async def test_population_survives_and_does_not_force_its_degree(self):
        self.runtime.classify.return_value.tema = 'ansiedad'
        self.runtime.verify_relevance.return_value = (set(), set())
        response, details = await self.query('Busco estudios sobre ansiedad en estudiantes de Ingeniería de Sistemas')
        self.assertEqual(response['estado'], 'ok')
        self.assertIn('estudiantes AND "ingeniería de Sistemas"', response['busquedas'][0]['cadena'])
        self.assertEqual(details['estado_consulta']['programas'], [])
        self.runtime.verify_relevance.assert_awaited_once()

    async def test_excluded_degree_cannot_be_recommended(self):
        response, details = await self.query('Inteligencia artificial, no para Ingeniería de Sistemas')
        self.assertNotIn(12, [p['id'] for p in response['programas_seleccionados']])
        self.assertEqual(details['estado_consulta']['programas_excluidos'], [12])

    async def test_omitted_theme_is_restored_before_semantic_review(self):
        response, details = await self.query('Busco inteligencia artificial para detectar cáncer en niños sin datos personales')
        self.assertIn('cancer en niños sin datos personales', details['tema'])
        self.assertEqual(self.runtime.verify_relevance.await_args.args[0], details['tema'])
        self.assertIn('cáncer', response['busquedas'][0]['cadena'])

    async def test_availability_does_not_restrict_semantic_candidates(self):
        self.runtime.classify.return_value.tema = 'aprendizaje automatico'
        self.runtime.verify_relevance.return_value = ({7}, {12})
        response, details = await self.query('Artículos en portugués sobre aprendizaje automático')
        self.assertEqual({p['id'] for p in self.runtime.verify_relevance.await_args.args[2]}, {12, 31})
        self.assertEqual(response['estado'], 'ok')
        self.assertEqual(response['programas_seleccionados'], [])
        self.assertIn('Idioma', {item['filtro'] for item in response['filtros_no_aplicados']})

    async def test_exclusion_is_reported_not_applied_as_inclusion(self):
        response, details = await self.query('Artículos que no estén en inglés sobre inteligencia artificial')
        self.assertEqual(details['filtros_catalogo'], {})
        self.assertTrue(any('excluir: en' in f['filtro'] for f in response['filtros_no_aplicados']))
        self.assertTrue(all('la(en)' not in s['cadena'] for s in response['busquedas']))

    async def test_language_as_topic_remains_in_query(self):
        self.runtime.classify.return_value = Intent(tipo='buscar_literatura', tema='enseñanza en inglés', idioma='es', restricciones_tematicas=['ingles'])
        _, details = await self.query('Busco estudios sobre enseñanza en inglés')
        self.assertEqual(details['filtros_catalogo'], {})
        self.assertIn('en ingles', details['tema'])

    async def test_structured_followup_skips_classifier_and_preserves_exclusion(self):
        _, first = await self.query('Inteligencia artificial, no para Ingeniería de Sistemas')
        self.runtime.classify.reset_mock()
        response, details = await self.query('Y en inglés', previous_state=first['estado_consulta'])
        self.runtime.classify.assert_not_awaited()
        self.assertEqual(details['tema'], 'inteligencia artificial')
        self.assertNotIn(12, [p['id'] for p in response['programas_seleccionados']])

    async def test_new_topic_does_not_inherit_structured_state(self):
        _, first = await self.query('Inteligencia artificial para Ingeniería de Sistemas en inglés')
        _, details = await self.query('Ahora busco inteligencia artificial', previous_state=first['estado_consulta'])
        self.assertEqual(details['filtros_catalogo'], {})
        self.assertEqual(details['estado_consulta']['programas'], [])

    async def test_general_and_platform_variants_do_not_depend_on_yake_or_titles(self):
        response, _ = await self.query('Inteligencia artificial para Ingeniería de Sistemas')
        self.assertEqual({row['plataforma_id'] for row in response['busquedas']}, {None, 3, 5})
        self.assertFalse(any(n == 'yake_extract_keywords' for n, _ in self.executed))
        self.assertFalse(any(n == 'get_platform_journal_title_unified' for n, _ in self.executed))

    async def test_insufficient_response_needs_no_yake(self):
        self.runtime.verify_relevance.return_value = (set(), set())
        self.runtime.classify.return_value.tema = 'geologia lunar'
        await self.query('Busco geología lunar')
        self.assertFalse(any(n == 'yake_extract_keywords' for n, _ in self.executed))
