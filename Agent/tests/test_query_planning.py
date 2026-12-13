"""Equivalencia, alcance y capacidades, sin red ni respuestas LLM prefabricadas."""
from collections import Counter
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
import unittest

from biblioteca_agent.contracts import RecommendationResponse, QueryState
from biblioteca_agent.query_planning import (
    GENERAL_SYNTAX, MIN_QUERY_TERMS, plan_notes, plan_topic, render_plan,
    render_recommendation, safe_proposals, term_count, vocabulary,
)
from biblioteca_agent.thesaurus import labels_and_relations
import test_flow_regressions as fixtures
from biblioteca_agent.interpretation import clean_topic
from biblioteca_agent.runtime import AgentRuntime, Intent
from biblioteca_agent.request_context import analysis


FLOOD_TOPIC = 'inundaciones mediante aprendizaje automático y sistemas de información geográfica'


class TopicPlanningTests(unittest.TestCase):
    def test_preserves_user_boolean_operators_and_precedence_in_general_query(self):
        topic = '(energía eólica OR energía solar) AND almacenamiento AND NOT baterías'
        plan = plan_topic(topic, ['energia eolica', 'energia solar'])
        expected = '(energia eolica OR energia solar) AND almacenamiento AND NOT baterias'
        self.assertEqual(render_recommendation(plan, GENERAL_SYNTAX), [expected])
        cleaned = clean_topic('Busca ' + topic, [], [])
        self.assertEqual(render_recommendation(plan_topic(cleaned), GENERAL_SYNTAX), [expected])
        self.assertEqual(render_recommendation(plan, {
            'operadores': {'AND': True, 'OR': True, 'NOT': False}, 'parentesis': True,
        }), [])
        self.assertEqual(term_count('bosques AND NOT (mineria OR urbanizacion) AND colombia'), 2)

    def test_does_not_offer_a_partly_translated_chain(self):
        syntax = {'operadores': {'AND': True, 'OR': True, 'NOT': True}, 'parentesis': False}
        incomplete = plan_topic('cambio climático y arrecifes de coral', use_thesaurus=True, allow_english=True)
        self.assertEqual(render_recommendation(incomplete, syntax), ['cambio climatico AND arrecifes de coral'])
        complete = plan_topic('cambio climático y biodiversidad', use_thesaurus=True, allow_english=True)
        self.assertIn('climate change AND biodiversity', render_recommendation(complete, syntax))
        self.assertNotIn('climate change AND biodiversidad', render_recommendation(complete, syntax))

    def test_compound_keeps_its_modifier_when_the_classifier_separates_it(self):
        plan = plan_topic('biodiversidad marina', ['biodiversidad', 'marina'], use_thesaurus=True)
        self.assertEqual(render_recommendation(plan, GENERAL_SYNTAX), ['biodiversidad marina'])

    def test_unesco_labels_are_distinguished_from_associated_concepts(self):
        alternatives, related = labels_and_relations('industria pesquera', 'es', allow_english=True)
        self.assertIn('fishing industry', {term for term, _ in alternatives})
        self.assertTrue(related)
        self.assertTrue(all('vocabularies.unesco.org/thesaurus/concept' in source
                            for _, source in (*alternatives, *related)))
        plan = plan_topic('industria pesquera', use_thesaurus=True, allow_english=True)
        self.assertIn('fishing industry', render_recommendation(plan, GENERAL_SYNTAX)[0])
        self.assertNotIn('fishing industry', render_recommendation(
            plan_topic('industria pesquera', use_thesaurus=True), GENERAL_SYNTAX)[0])
        self.assertTrue(all(term not in {option for group in plan.groups for option in group.options}
                            for term, _ in plan.related))
        interdisciplinary = plan_topic('competencia digital e industria pesquera',
                                       use_thesaurus=True, allow_english=True)
        self.assertGreaterEqual(term_count(render_recommendation(interdisciplinary, GENERAL_SYNTAX)[0]), 4)

    def test_unesco_access_terms_do_not_turn_related_subjects_into_synonyms(self):
        aliases, _ = labels_and_relations('proteccion de datos', 'es', allow_english=True)
        self.assertNotIn('cibercrimen', {term for term, _ in aliases})
        aliases, _ = labels_and_relations('calentamiento global', 'es', allow_english=True)
        self.assertNotIn('efecto invernadero', {term for term, _ in aliases})
        aliases, _ = labels_and_relations('sueño', 'es', allow_english=True)
        self.assertNotIn('dreams', {term for term, _ in aliases})

    def test_explicit_exclusion_uses_only_supported_syntax(self):
        plan = plan_topic('políticas educativas pero no sobre videojuegos', use_thesaurus=True)
        general = render_recommendation(plan, GENERAL_SYNTAX)[0]
        self.assertTrue(general.endswith(' AND NOT videojuegos'))
        self.assertEqual(term_count(general), term_count(general.removesuffix(' AND NOT videojuegos')))
        syntax = {'operadores': {'AND': True, 'NOT': False}, 'parentesis': False}
        self.assertTrue(all('videojuegos' not in chain for chain in render_recommendation(plan, syntax)))
        self.assertIn('Exclusión solicitada no aplicada', plan_notes(plan, syntax))

    def test_generic_groups_multiple_exclusions_and_platform_can_use_an_equivalent(self):
        plan = plan_topic('políticas educativas excepto videojuegos o robótica')
        self.assertEqual(render_recommendation(plan, GENERAL_SYNTAX),
                         ['politicas educativas AND NOT (videojuegos OR robotica)'])
        syntax = {'operadores': {'AND': True, 'OR': False, 'NOT': True}, 'parentesis': False}
        self.assertEqual(render_recommendation(plan, syntax),
                         ['politicas educativas AND NOT videojuegos AND NOT robotica'])

    def test_eight_terms_count_boolean_operands_not_plurals_or_words_in_a_phrase(self):
        plan = plan_topic(FLOOD_TOPIC)
        chains = render_plan(plan, GENERAL_SYNTAX, minimum_terms=MIN_QUERY_TERMS)
        self.assertEqual(len(chains), 1)
        self.assertEqual(term_count(chains[0]), 8)
        self.assertTrue(all(term in chains[0] for term in (
            'anegamientos', 'machine learning', 'sistemas de informacion geografica OR', ' OR sig OR gis')))
        self.assertNotIn(' OR inundacion ', chains[0])
        self.assertEqual(term_count('(inundacion OR inundaciones)'), 1)
        self.assertEqual(term_count('ingeniería de sistemas'), 1)

    def test_compound_is_not_split_into_unrelated_words(self):
        plan = plan_topic('ingeniería de sistemas', ['ingeniería', 'sistemas'])
        self.assertEqual(render_plan(plan, GENERAL_SYNTAX), ['ingenieria de sistemas'])

    def test_strict_queries_do_not_fall_back_to_raw_text_or_unsupported_operators(self):
        syntax = {'operadores': {'AND': True, 'OR': False}, 'parentesis': False}
        self.assertEqual(render_plan(plan_topic(FLOOD_TOPIC), syntax, minimum_terms=MIN_QUERY_TERMS), [])
        self.assertEqual(render_plan(plan_topic(FLOOD_TOPIC + ' sin datos personales'),
                                     GENERAL_SYNTAX, minimum_terms=MIN_QUERY_TERMS), [])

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
        for topic in ('diabetes', 'síntesis', 'metabioplásticos', 'C++', 'C#', 'COVID-19'):
            plan = plan_topic(topic)
            self.assertEqual(len(plan.groups[0].options), 1)
        self.assertEqual(render_plan(plan_topic('C++ y C#'), GENERAL_SYNTAX), ['c++ AND c#'])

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

    def test_vocabulary_is_explainable_and_not_editorial_data(self):
        version, families = vocabulary()
        self.assertTrue(version)
        required = {'id', 'language', 'terms', 'basis', 'expand_from'}
        self.assertTrue(all(row['basis'] and required <= set(row) <= required | {'source', 'surface_terms'}
                            for row in families))
        self.assertTrue(all(row['source'].startswith('https://') for row in families if 'source' in row))

    def test_public_contract_enforces_variant_budgets(self):
        data = {'estado': 'informacion_insuficiente', 'mensaje': 'Orientación general.',
                'programas_seleccionados': [], 'filtros_no_aplicados': [], 'busquedas': [
                     {'plataforma_id': None, 'plataforma': 'generica', 'cadena': 'modelos', 'justificacion': 'Orientación.'}] * 6}
        with self.assertRaises(ValueError):
            RecommendationResponse.model_validate(data)
        data['busquedas'] = data['busquedas'][:5]
        RecommendationResponse.model_validate(data)


class PlanningRuntimeTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.FlowRegressionTests.asyncSetUp
    query = fixtures.FlowRegressionTests.query

    async def test_platform_without_registered_syntax_uses_defaults_without_fields(self):
        script = self.runtime.script

        async def with_defaults(name, args):
            result = await script(name, args)
            if name == 'get_valid_sintaxis':
                for row in result['sintaxis']:
                    if row['plataforma_id'] == 3:
                        row.update(configurada=False, **GENERAL_SYNTAX)
                        row['campos'] = {}
            return result

        self.runtime.script = with_defaults
        prompt = '(Inteligencia artificial OR aprendizaje automático) AND educación AND NOT programación'
        self.runtime.classify.return_value = Intent(tipo='buscar_literatura', tema='inteligencia artificial', idioma='es')
        response, _ = await self.query(prompt)
        expected = prompt
        self.assertEqual({(search['plataforma_id'], search['cadena']) for search in response['busquedas']},
                         {(3, expected), (None, expected)})

    async def test_explicit_exclusion_survives_in_general_when_platform_does_not_allow_it(self):
        prompt = 'Inteligencia artificial en educación, pero no sobre programación'
        self.runtime.classify.return_value = Intent(tipo='buscar_literatura', tema=prompt, idioma='es')
        response, _ = await self.query(prompt)
        self.assertTrue(any(row['plataforma_id'] is None and row['cadena'].endswith(' AND NOT programación')
                            for row in response['busquedas']))
        self.assertTrue(any(row['plataforma_id'] == 5 and row['filtro'] == 'Exclusión temática: programación'
                            for row in response['filtros_no_aplicados']))

    async def test_model_cannot_move_explicit_publication_languages_back_into_theme(self):
        prompt = 'Aprendizaje automático para Ingeniería de Sistemas, en español o portugués'
        self.runtime.classify.return_value = Intent(tipo='buscar_literatura', tema=prompt, idioma='es',
                                                   restricciones_tematicas=['español', 'portugues'])
        response, details = await self.query(prompt)
        self.assertEqual(details['filtros_catalogo'], {'1': ['es', 'pt']})
        self.assertNotIn('portugues', details['tema'])
        self.assertTrue(any(row['cadena'].endswith(' AND (la(es) OR la(pt))') for row in response['busquedas']))

    async def test_short_supported_query_is_returned_without_copying_the_request(self):
        self.runtime.classify.return_value = Intent(tipo='buscar_literatura', tema='inundaciones', idioma='es')
        response, details = await self.query('Busca sobre inundaciones')
        self.assertEqual(details['tema'], 'inundaciones')
        self.assertEqual(details['mapa_conceptos']['concepts'][0]['anchor'], 'inundaciones')
        self.assertTrue(response['busquedas'])
        self.assertTrue(all('busca sobre' not in row['cadena'] for row in response['busquedas']))

    async def test_strategy_keeps_scope_and_filter_when_platform_can_group(self):
        self.runtime.classify.return_value = Intent(tipo='buscar_literatura', tema=FLOOD_TOPIC, idioma='es')
        response, details = await self.query(f'Busca sobre {FLOOD_TOPIC} en español o portugués')
        self.assertEqual(response['estado'], 'ok')
        self.assertTrue(response['busquedas'])
        for search in response['busquedas']:
            self.assertNotIn('busca', search['cadena'])
            if search['plataforma_id'] == 3:
                self.assertIn(' AND (la(es) OR la(pt))', search['cadena'])
        self.assertTrue(any(row['plataforma_id'] is None for row in response['busquedas']))
        self.assertIn('Idioma', {row['filtro'] for row in response['filtros_no_aplicados']})

    async def test_request_mentioning_an_index_yields_a_neutral_query(self):
        self.runtime.classify.return_value = Intent(tipo='buscar_literatura', tema='economía laboral', idioma='es')
        response, _ = await self.query('Quiero artículos indexados en Scopus y Web of Science sobre economía laboral')
        self.assertEqual(response['programas_seleccionados'], [])
        searches = {row['plataforma']: row['cadena'] for row in response['busquedas']}
        self.assertEqual(searches, {'Scopus': 'TITLE-ABS-KEY("economía laboral")',
                                  'Web of Science': 'TS=("economía laboral")', 'generica': '"economía laboral"'})
        self.assertTrue(all(row['plataforma_id'] is None for row in response['busquedas']))

    async def test_resource_modifier_and_academic_purpose_are_not_search_terms(self):
        prompts = (
            ('Recomiéndame artículos científicos sobre innovación docente', 'innovacion docente'),
            ('Estoy haciendo una tesis y necesito investigar la innovación docente', 'innovacion docente'),
        )
        self.runtime.classify.return_value = Intent(tipo='buscar_literatura', tema='innovación docente', idioma='es')
        for prompt, expected_topic in prompts:
            with self.subTest(prompt=prompt):
                response, details = await self.query(prompt)
                self.assertEqual(details['tema'], expected_topic)
                self.assertTrue(response['busquedas'])
                self.assertNotRegex(str(response['busquedas']), 'cientificos|haciendo|tesis')

    async def test_platform_with_more_relevant_programs_wins_over_journal_volume(self):
        script = self.runtime.script

        async def skew_volume(name, args):
            result = await script(name, args)
            if name == 'get_platforms_related_to_programs':
                for platform in result['plataformas']:
                    if platform['plataforma_id'] == 3:
                        platform['programas'] = [
                            row for row in platform['programas'] if row['programa_id'] == 12
                        ]
                        platform['cantidad_revistas_total'] = 900
            return result

        self.runtime.script = skew_volume
        response, _ = await self.query('Inteligencia artificial')
        self.assertEqual(response['estado'], 'ok')
        self.assertEqual(list(dict.fromkeys(row['plataforma_id'] for row in response['busquedas'])), [None, 5, 3])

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
        self.assertEqual(result['estado'], 'ok')
        self.assertEqual(result['programas_seleccionados'], [])
        self.assertIsNone(result['busquedas'][0]['plataforma_id'])
        self.assertTrue(any(' OR ' in row['cadena'] for row in result['busquedas']))
        self.assertIn(' AND ', result['busquedas'][0]['cadena'])
        self.assertNotIn('pha', result['busquedas'][0]['cadena'])
        self.assertTrue(details['mapa_conceptos']['concepts'])

    async def test_platform_variants_keep_registered_filters_on_every_query(self):
        self.runtime.classify.return_value = Intent(tipo='buscar_literatura', tema='aprendizaje automático', idioma='es')
        result, details = await self.query('Aprendizaje automático para Ingeniería de Sistemas en español')
        self.assertEqual(result['estado'], 'ok')
        self.assertTrue(all(count <= 3 for count in Counter(row['plataforma_id'] for row in result['busquedas']).values()))
        self.assertTrue(any(term['source'] == 'vocabulario'
                            for group in details['mapa_conceptos']['concepts'] for term in group['terms']))
        unsupported = {row['plataforma_id'] for row in result['filtros_no_aplicados']}
        for row in result['busquedas']:
            if row['plataforma_id'] not in unsupported:
                self.assertIn('la(es)', row['cadena'])

    async def test_closed_clarification_keeps_user_topic_without_assuming_a_sense(self):
        state = QueryState(tema='modelos', rondas_aclaracion=2, aclaracion_pendiente=True,
                           interpretaciones_pendientes=['modelos educativos', 'modelos computacionales'])
        self.runtime.classify.return_value = Intent(tipo='buscar_literatura', tema='modelos', idioma='es')
        result, details = await self.query('No sé', previous_state=state)
        self.assertEqual([(row['plataforma_id'], row['cadena']) for row in result['busquedas']],
                         [(None, '"modelos educativos"'), (None, '"modelos computacionales"')])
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
        self.assertTrue(general)
        self.assertTrue(any(' OR ' in row['cadena'] for row in general))
        self.assertEqual(details['cobertura_tematica'], 'parcial')
