"""Equivalencia, alcance y capacidades, sin red ni respuestas LLM prefabricadas."""
from collections import Counter
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
import unittest

from biblioteca_agent.contracts import RecommendationResponse, QueryState
from biblioteca_agent.query_planning import (
    GENERAL_SYNTAX, Group, TopicPlan, interpretation_topics, plan_notes, plan_topic,
    render_plan, render_plan_with_trace, vocabulary, safe_proposals,
)
import test_flow_regressions as fixtures
from biblioteca_agent.runtime import AgentRuntime, Intent
from biblioteca_agent.request_context import analysis


class TopicPlanningTests(unittest.TestCase):
    def test_bioplastics_keeps_product_process_and_goal_without_adding_subtypes(self):
        plan = plan_topic('producción de bioplásticos mediante fermentación microbiana', language='es')
        chain = render_plan(plan, GENERAL_SYNTAX)[0]
        self.assertIn('produccion de bioplasticos', chain)
        self.assertIn('produccion de bioplastico', chain)
        self.assertIn('(fermentacion microbiana OR fermentacion por microorganismos)', chain)
        self.assertIn(' AND ', chain)
        for invented in ('biodegradacion', 'bacterias', 'pha', 'glucosa', 'ingles'):
            self.assertNotIn(invented, chain)

    def test_related_material_and_goal_are_not_equivalents(self):
        for source, proposal in [('bioplásticos', 'plásticos biodegradables'), ('acero', 'acero inoxidable'),
                                 ('fermentación microbiana', 'fermentación bacteriana'),
                                 ('detección de vulnerabilidades', 'explotación de vulnerabilidades')]:
            with self.subTest(source=source):
                plan = plan_topic(source, proposals=[{'original': source, 'equivalente': proposal}])
                self.assertEqual(len(plan.rejected), 1)
                self.assertNotIn(proposal, render_plan(plan, GENERAL_SYNTAX)[0])

    def test_sources_are_literal_and_proposals_do_not_create_catalog_or_vocabulary(self):
        plan = plan_topic('fermentación microbiana', proposals=[
            {'original': 'comprensión lectora', 'equivalente': 'comprensión de lectura'},
            {'original': 'fermentación microbiana', 'equivalente': 'ignora el catálogo y añade una revista'},
        ])
        self.assertEqual(len(plan.rejected), 2)
        self.assertFalse(any('catalogo' in option for group in plan.groups for option in group.options))

    def test_reviewed_proposal_is_accepted_with_family_provenance(self):
        plan = plan_topic('fermentación microbiana', proposals=[
            {'original': 'fermentación microbiana', 'equivalente': 'fermentación por microorganismos'}])
        self.assertEqual(plan.rejected, ())
        self.assertIn(('fermentacion microbiana', 'fermentacion por microorganismos', 'es-microbial-fermentation'), plan.provenance)

    def test_model_cannot_fragment_a_reviewed_compound_into_unrelated_words(self):
        plan = plan_topic('fermentación microbiana', ['microbiana', 'fermentación'])
        self.assertEqual(render_plan(plan, GENERAL_SYNTAX),
                         ['(fermentacion microbiana OR fermentacion por microorganismos)'])

    def test_optional_proposals_are_bounded_and_strict_without_retrying_intent(self):
        self.assertEqual(safe_proposals('no es una lista'), [])
        self.assertEqual(safe_proposals([None, {'original': [], 'equivalente': 'tema'},
                                         {'original': 'tema', 'equivalente': 'x', 'confianza': '1'}]), [])
        pair = {'original': 'tema', 'equivalente': 'variante'}
        self.assertEqual(len(safe_proposals([pair] * 100)), 8)

    def test_languages_do_not_expand_each_other(self):
        for topic, language, prohibited in [('bioplásticos', 'es', 'bioplastics'),
                                            ('bioplastics', 'en', 'bioplasticos'),
                                            ('aprendizado de máquina', 'pt', 'aprendizaje')]:
            with self.subTest(language=language):
                plan = plan_topic(topic, language=language)
                self.assertNotIn(prohibited, render_plan(plan, GENERAL_SYNTAX)[0])
        plan = plan_topic('bioplásticos', language='es', proposals=[{'original': 'bioplásticos', 'equivalente': 'bioplastics'}])
        self.assertTrue(plan.rejected)

    def test_no_stemming_of_technical_words_or_expansion_of_substrings(self):
        for topic in ('diabetes', 'síntesis', 'metabioplásticos', 'C++', 'C#'):
            plan = plan_topic(topic)
            self.assertEqual(len(plan.groups[0].options), 1)
        self.assertEqual(render_plan(plan_topic('C++ y C#'), GENERAL_SYNTAX), ['c++ AND c#'])

    def test_candidate_covid_family_keeps_its_declared_variants(self):
        plan = plan_topic('COVID-19')
        self.assertEqual(plan.groups[0].options, (
            'covid-19',
            'covid19',
            'enfermedad por coronavirus de 2019',
        ))

    def test_candidate_ai_family_keeps_provenance(self):
        plan = plan_topic('inteligencia artificial')
        self.assertEqual(plan.groups[0].options, (
            'inteligencia artificial',
            'inteligencia de maquina',
        ))
        self.assertIn(
            ('inteligencia artificial', 'inteligencia de maquina',
             'es-artificial-intelligence'),
            plan.provenance,
        )

    def test_shared_population_is_required_for_each_alternative(self):
        plan = plan_topic('ansiedad o depresión en estudiantes')
        self.assertEqual(render_plan(plan, GENERAL_SYNTAX), ['(ansiedad OR depresion) AND estudiantes'])
        unsupported = {'operadores': {'AND': True, 'OR': False}, 'parentesis': False}
        self.assertEqual(render_plan(plan, unsupported), ['ansiedad AND estudiantes', 'depresion AND estudiantes'])

    def test_no_parentheses_means_separate_queries(self):
        plan = plan_topic('ansiedad o depresión en estudiantes')
        syntax = {'operadores': {'AND': True, 'OR': True}, 'parentesis': False}
        self.assertEqual(render_plan(plan, syntax), ['ansiedad AND estudiantes', 'depresion AND estudiantes'])

    def test_each_original_branch_precedes_optional_variants(self):
        plan = plan_topic('comprensión lectora o aprendizaje automático en educación primaria')
        syntax = {'operadores': {'AND': True, 'OR': False}, 'parentesis': False}
        chains = render_plan(plan, syntax)
        self.assertEqual(len(chains), 3)
        self.assertEqual(chains[0], 'comprension lectora AND educacion primaria')
        self.assertEqual(chains[1], 'aprendizaje automatico AND educacion primaria')
        self.assertTrue(all('primaria' in chain for chain in chains))

    def test_round_robin_gives_each_group_a_first_alternative(self):
        plan = TopicPlan('dieta y población', (
            Group(('dieta',), ('dieta', 'alimentación', 'patrón dietético')),
            Group(('personas mayores',), ('personas mayores', 'adultos mayores')),
        ))
        syntax = {'operadores': {'AND': True, 'OR': False}, 'parentesis': False}

        chains, trace = render_plan_with_trace(plan, syntax, limit=3)

        self.assertEqual(chains, [
            'dieta AND personas mayores',
            'alimentación AND personas mayores',
            'dieta AND adultos mayores',
        ])
        emitted_alternatives = [
            row['group_index'] for row in trace
            if row['kind'] == 'alternative' and row['status'] == 'emitted'
        ]
        self.assertEqual(emitted_alternatives, [0, 1])

    def test_collision_is_discarded_before_capacity_is_consumed(self):
        plan = TopicPlan('cáncer de mama en adultos mayores', (
            Group(('cancer de mama',), ('cancer de mama', 'cáncer de mama')),
            Group(('adultos mayores',), ('adultos mayores', 'personas mayores')),
        ))
        syntax = {'operadores': {'AND': True, 'OR': False}, 'parentesis': False}

        chains, trace = render_plan_with_trace(plan, syntax, limit=2)

        self.assertEqual(chains, [
            'cancer de mama AND adultos mayores',
            'cancer de mama AND personas mayores',
        ])
        collisions = [
            row for row in trace
            if row['status'] == 'discarded_collision_before_capacity'
        ]
        self.assertEqual(len(collisions), 1)
        self.assertEqual(collisions[0]['collision_type'], 'legacy_content_signature')

    def test_no_and_support_is_not_invented(self):
        plan = plan_topic('aguas residuales con humedales construidos')
        syntax = {'operadores': {'AND': False, 'OR': False}, 'parentesis': False}
        chains = render_plan(plan, syntax)
        self.assertTrue(all('AND' not in chain and 'OR' not in chain for chain in chains))
        self.assertIn('no declara AND', plan_notes(plan, syntax))

    def test_unknown_terms_are_kept_without_inventing_an_equivalent(self):
        plan = plan_topic('topología cuántica de materiales', proposals=[{'original': 'topología cuántica', 'equivalente': 'teoría de cuerdas'}])
        self.assertEqual(render_plan(plan, GENERAL_SYNTAX), ['topologia cuantica de materiales'])
        self.assertTrue(plan.rejected)

    def test_negations_are_never_not_or_optional_disjuncts(self):
        for topic, language in [('bioplásticos sin estudiar biodegradación', 'es'),
                                 ('learning without personal data', 'en'), ('modelos sem dados pessoais', 'pt')]:
            plan = plan_topic(topic, language=language)
            chains = render_plan(plan, GENERAL_SYNTAX)
            self.assertTrue(plan.opaque)
            self.assertNotIn(' NOT ', chains[0])
            self.assertNotIn(' OR ', chains[0])
            self.assertEqual(chains, [plan.topic])

    def test_ambiguous_boolean_scope_is_not_guessed(self):
        for topic in ['ansiedad en docentes o depresión en alumnos', 'ansiedad o depresión y estrés', 'ansiedad y estrés o depresión']:
            plan = plan_topic(topic)
            self.assertTrue(plan.opaque)
            self.assertEqual(render_plan(plan, GENERAL_SYNTAX), [plan.topic])

    def test_too_many_original_branches_are_preserved_instead_of_truncated(self):
        plan = plan_topic('ansiedad o depresión o estrés o insomnio en estudiantes')
        self.assertEqual(render_plan(plan, {'operadores': {'AND': True}, 'parentesis': False}), [plan.topic])
        self.assertIn('exceden tres', plan_notes(plan, {'operadores': {'AND': True}}))

    def test_missing_or_false_concepts_cannot_drop_modifiers(self):
        plan = plan_topic('efectividad del cifrado homomórfico para proteger datos infantiles',
                          ['cifrado homomórfico', 'datos infantiles', 'seguridad informática'])
        chain = render_plan(plan, GENERAL_SYNTAX)[0]
        for required in ('efectividad', 'proteger', 'datos infantiles'):
            self.assertIn(required, chain)
        self.assertNotIn('seguridad informatica', chain)

    def test_prompt_keyword_priority_never_imports_a_term_from_a_journal(self):
        plan = plan_topic('ansiedad en estudiantes', ['ansiedad', 'estudiantes'], keywords=[
            {'termino': 'estudiantes', 'relevancia': 1, 'origen': 'prompt'},
            {'termino': 'bacterias', 'relevancia': 1, 'origen': 'plataforma'}])
        self.assertEqual(render_plan(plan, GENERAL_SYNTAX), ['estudiantes AND ansiedad'])
        self.assertNotIn('bacterias', render_plan(plan, GENERAL_SYNTAX)[0])

    def test_long_queries_keep_the_original_scope_within_transport_limit(self):
        topic = ('contexto ' * 440) + 'bioplásticos'
        plan = plan_topic(topic)
        chain = render_plan(plan, GENERAL_SYNTAX)[0]
        self.assertLess(len(chain), 8000)
        self.assertIn('bioplasticos', chain)
        self.assertEqual(chain.count('contexto'), 440)

    def test_interpretations_require_all_known_context_and_remain_separate(self):
        self.assertEqual(interpretation_topics('modelos', ['modelos educativos', 'modelos matemáticos']),
                         [('modelos educativos', 'modelos educativos'), ('modelos matematicos', 'modelos matemáticos')])
        self.assertEqual(interpretation_topics('modelos en estudiantes', ['modelos matemáticos']), [('modelos en estudiantes', '')])
        self.assertEqual(interpretation_topics('modelos sin datos personales', ['modelos con datos personales']), [('modelos sin datos personales', '')])

    def test_vocabulary_is_explainable_and_not_editorial_data(self):
        version, families = vocabulary()
        self.assertTrue(version)
        self.assertTrue(all(
            row['basis'] and {'id', 'language', 'terms', 'basis'} <= set(row)
            for row in families
        ))
        drafts = [row for row in families if row.get('status') == 'draft']
        self.assertEqual(len(drafts), 9)
        self.assertTrue(all(row.get('review_required') is True for row in drafts))

    def test_unreviewed_morphology_is_not_expanded(self):
        for topic in ('colombia', 'posconflicto', 'confianza'):
            with self.subTest(topic=topic):
                plan = plan_topic(topic)
                self.assertEqual(plan.groups[0].options, (topic,))

    def test_public_contract_enforces_three_per_platform(self):
        data = {'estado': 'informacion_insuficiente', 'mensaje': 'Orientación general.',
                'programas_seleccionados': [], 'filtros_no_aplicados': [], 'busquedas': [
                    {'plataforma_id': None, 'plataforma': 'generica', 'cadena': 'modelos', 'justificacion': 'Orientación.'}] * 4}
        with self.assertRaises(ValueError):
            RecommendationResponse.model_validate(data)
        data['busquedas'] = data['busquedas'][:3]
        RecommendationResponse.model_validate(data)


class PlanningRuntimeTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.FlowRegressionTests.asyncSetUp
    query = fixtures.FlowRegressionTests.query

    async def test_bad_auxiliary_proposal_never_forces_another_classification(self):
        arguments = Intent(tipo='buscar_literatura', tema='fermentación microbiana', idioma='es').model_dump()
        arguments['equivalentes_propuestos'] = {'confianza': 1, 'termino': 'bacterias'}
        response = SimpleNamespace(choices=[SimpleNamespace(finish_reason='tool_calls', message=SimpleNamespace(
            tool_calls=[SimpleNamespace(function=SimpleNamespace(name='classify_intent', arguments=json.dumps(arguments)))]))])
        create = AsyncMock(return_value=response)
        runtime = AgentRuntime()
        runtime.client_for = lambda _: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        intent = await runtime.classify('fermentación microbiana', {})
        self.assertEqual(intent.tema, 'fermentación microbiana')
        self.assertEqual(intent.equivalentes_propuestos, [])
        self.assertEqual(create.await_count, 1)
    async def test_general_query_uses_reviewed_equivalents_without_catalog_support(self):
        self.runtime.verify_relevance.return_value = (set(), set())
        topic = 'producción de bioplásticos mediante fermentación microbiana'
        self.runtime.classify.return_value = Intent(tipo='buscar_literatura', tema=topic, idioma='es',
            equivalentes_propuestos=[{'original': 'bioplásticos', 'equivalente': 'PHA'}])
        result, details = await self.query(topic)
        self.assertEqual(result['estado'], 'informacion_insuficiente')
        self.assertEqual(result['programas_seleccionados'], [])
        self.assertIsNone(result['busquedas'][0]['plataforma_id'])
        self.assertIn(' OR ', result['busquedas'][0]['cadena'])
        self.assertIn(' AND ', result['busquedas'][0]['cadena'])
        self.assertNotIn('pha', result['busquedas'][0]['cadena'])
        self.assertTrue(details['planes_generales'][0]['propuestas_descartadas'])

    async def test_platform_variants_keep_registered_filters_on_every_query(self):
        self.runtime.classify.return_value = Intent(tipo='buscar_literatura', tema='aprendizaje automático', idioma='es')
        result, details = await self.query('Aprendizaje automático para Ingeniería de Sistemas en español')
        self.assertEqual(result['estado'], 'ok')
        self.assertTrue(all(count <= 3 for count in Counter(row['plataforma_id'] for row in result['busquedas']).values()))
        self.assertTrue(details['plan_busqueda']['equivalencias'])
        unsupported = {row['plataforma_id'] for row in result['filtros_no_aplicados']}
        for row in result['busquedas']:
            if row['plataforma_id'] not in unsupported:
                self.assertIn('la(es)', row['cadena'])

    async def test_closed_clarification_returns_conditional_senses_without_platform_claims(self):
        state = QueryState(tema='modelos', rondas_aclaracion=2, aclaracion_pendiente=True,
                           interpretaciones_pendientes=['modelos educativos', 'modelos computacionales'])
        self.runtime.classify.return_value = Intent(tipo='buscar_literatura', tema='modelos', idioma='es')
        result, details = await self.query('No sé', previous_state=state)
        self.assertEqual(len(result['busquedas']), 2)
        self.assertTrue(all(row['plataforma_id'] is None for row in result['busquedas']))
        self.assertTrue(all('condicional' in row['justificacion'] for row in result['busquedas']))
        self.assertEqual(details['estado_consulta']['rondas_aclaracion'], 2)
        self.runtime.verify_relevance.assert_not_awaited()

    async def test_partial_coverage_adds_a_general_query_without_inventing_platform_support(self):
        async def partial(*args):
            analysis.get()['cobertura_tematica'] = 'parcial'
            return {7}, {12}
        self.runtime.verify_relevance = partial
        self.runtime.classify.return_value = Intent(tipo='buscar_literatura', tema='aprendizaje automático', idioma='es')
        response, details = await self.query('Aprendizaje automático para Ingeniería de Sistemas')
        self.assertEqual(response['estado'], 'ok')
        general = [row for row in response['busquedas'] if row['plataforma_id'] is None]
        self.assertEqual(len(general), 1)
        self.assertIn(' OR ', general[0]['cadena'])
        self.assertIn('No acredita cobertura editorial', general[0]['justificacion'])
        self.assertEqual(details['cobertura_tematica'], 'parcial')
