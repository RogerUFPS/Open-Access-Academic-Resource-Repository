"""Reglas y flujo con interpretaciones controladas: no miden acierto del LLM."""
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from biblioteca_agent.academic import select_diverse
from biblioteca_agent.config import PROJECT_ROOT
from biblioteca_agent.contracts import QueryRequest
from biblioteca_agent.disciplinary import (ResearchReading, education_evidence, policy,
                                           resolve_reading, source_spans)
from biblioteca_agent.text import normalize_text
from biblioteca_agent.request_context import analysis
from biblioteca_agent.runtime import AgentRuntime, Intent
from biblioteca_agent.verification import uncovered_facets

PATH = PROJECT_ROOT / 'tests/fixtures/disciplinary_catalog.json'
CATALOG = json.loads(PATH.read_text())


def reading(*rows):
    return ResearchReading(aspectos=[dict(zip(('texto', 'rol', 'dominio'), row)) for row in rows])


def resolve(topic, value, catalog=CATALOG):
    return resolve_reading(value, topic, catalog['areas'], catalog['programas'])


class PolicyTests(unittest.TestCase):
    def test_literal_options_include_subject_purpose_and_material_separately(self):
        topic = 'enseñanza de fracciones con material manipulativo en primaria'
        spans = source_spans(topic)
        self.assertIn('fracciones', spans)
        self.assertIn('enseñanza', spans)
        self.assertIn('material manipulativo', spans)
        self.assertTrue(all(normalize_text(s) in normalize_text(topic) for s in spans))

    def test_literal_options_are_bounded_even_for_long_topics(self):
        spans = source_spans(' '.join('palabra' + str(i) for i in range(400)))
        self.assertLessEqual(len(spans), 128)
        self.assertTrue(all(len(s) <= 220 for s in spans))

    def test_policy_has_version_provenance_and_no_unknown_domains(self):
        self.assertEqual(policy()['version'], 3)
        self.assertEqual(len(policy()['digest']), 64)
        self.assertTrue(all(p['procedencia'] for p in policy()['programas']))

    def test_broad_domain_alone_does_not_establish_specialization(self):
        profiles = [row['programa'] for row in policy()['programas'] if row.get('anclas_por_dominio')]
        areas = [{'id': 1, 'nombre': 'medicina y salud'}, {'id': 2, 'nombre': 'conflictos sociales'}]
        programs = [{'id': index, 'nombre': name, 'areas': [1, 2]} for index, name in enumerate(profiles, 1)]
        catalog = {'areas': areas, 'programas': programs}
        for topic, domain, expected in (
            ('prevención de enfermedades crónicas', 'medicina y salud', set()),
            ('auditoría de la calidad asistencial', 'medicina y salud', {1}),
            ('riesgos para la salud ocupacional', 'medicina y salud', {2}),
            ('polarización de discursos públicos', 'conflictos sociales', set()),
            ('desplazamiento por conflicto armado', 'conflictos sociales', {3}),
        ):
            with self.subTest(topic=topic):
                _, selected, _, _ = resolve(topic, reading((topic, 'objeto', domain)), catalog)
                self.assertEqual(selected, expected)

    def test_math_teaching_requires_subject_and_purpose(self):
        value = reading(('fracciones', 'objeto', 'matemáticas'),
                        ('enseñanza de fracciones', 'proposito', 'métodos de enseñanza y estudio'))
        _, selected, facets, question = resolve('enseñanza de fracciones', value)
        self.assertIn(19, selected)
        self.assertTrue({38, 44} & selected)
        self.assertNotIn(32, selected)
        self.assertFalse(question)
        candidates = [{'id': p, 'puntuacion': 1} for p in sorted(selected)]
        chosen = select_diverse(candidates, CATALOG['programas'], facets)
        self.assertEqual(len(chosen), 2)
        self.assertIn(19, [p['id'] for p in chosen])

    def test_incomplete_teaching_interpretation_requests_specific_context(self):
        _, _, _, question = resolve('enseñanza de fracciones', reading(
            ('enseñanza de fracciones', 'objeto', 'métodos de enseñanza y estudio')))
        self.assertIn('contenido', question)
        self.assertIn('nivel educativo', question)

    def test_education_evidence_requires_explicit_markers(self):
        self.assertTrue(education_evidence('educación ambiental en escuelas rurales'))
        self.assertTrue(education_evidence('estrategias para enseñar en secundaria'))
        self.assertTrue(education_evidence('didáctica de las ciencias'))
        self.assertFalse(education_evidence(
            'microplásticos como vectores de contaminantes en agua dulce'))

    def test_educational_facet_without_evidence_does_not_accredit_programs(self):
        topic = 'microplasticos como vectores de contaminantes en agua dulce'
        accepted, selected, facets, question = resolve(topic, reading(
            (topic, 'objeto', 'ciencias de la vida y biología'),
            (topic, 'proposito', 'métodos de enseñanza y estudio')))
        self.assertNotIn(15, accepted)
        self.assertFalse({38, 44} & selected)
        self.assertIn(41, selected)
        self.assertFalse(any(f['dominio'] == 'métodos de enseñanza y estudio' for f in facets))
        self.assertFalse(question)

    def test_educational_facet_with_evidence_keeps_programs(self):
        topic = 'enseñanza de fracciones'
        accepted, selected, facets, question = resolve(topic, reading(
            ('fracciones', 'objeto', 'matemáticas'),
            ('enseñanza de fracciones', 'proposito', 'métodos de enseñanza y estudio')))
        self.assertIn(15, accepted)
        self.assertTrue({38, 44} & selected)
        self.assertTrue(any(f['dominio'] == 'métodos de enseñanza y estudio' for f in facets))
        self.assertFalse(question)

    def test_technical_learning_is_not_educational_evidence(self):
        for phrase in ('aprendizaje automático',
                       'aprendizaje profundo',
                       'aprendizaje supervisado',
                       'aprendizaje por refuerzo',
                       'machine learning',
                       'aprendizaje automático para clasificar imágenes satelitales'):
            with self.subTest(phrase=phrase):
                self.assertFalse(education_evidence(phrase))

    def test_educational_learning_keeps_evidence(self):
        for phrase in ('aprendizaje de las matemáticas',
                       'dificultades de aprendizaje en primaria',
                       'educación ambiental',
                       'estrategias para enseñar en secundaria'):
            with self.subTest(phrase=phrase):
                self.assertTrue(education_evidence(phrase))

    def test_educational_metodo_without_evidence_does_not_accredit_programs(self):
        topic = 'microplasticos como vectores de contaminantes en agua dulce'
        accepted, selected, facets, question = resolve(topic, reading(
            (topic, 'objeto', 'ciencias de la vida y biología'),
            (topic, 'metodo', 'métodos de enseñanza y estudio')))
        self.assertNotIn(15, accepted)
        self.assertFalse({38, 44, 51} & selected)
        self.assertIn(41, selected)
        self.assertFalse(any(f['dominio'] == 'métodos de enseñanza y estudio' for f in facets))
        self.assertFalse(question)

    def test_educational_metodo_with_evidence_keeps_programs(self):
        topic = 'enseñanza de fracciones'
        accepted, selected, facets, question = resolve(topic, reading(
            ('fracciones', 'objeto', 'matemáticas'),
            (topic, 'metodo', 'métodos de enseñanza y estudio')))
        self.assertIn(15, accepted)
        self.assertTrue({38, 44, 51} & selected)
        self.assertTrue(any(f['dominio'] == 'métodos de enseñanza y estudio' for f in facets))

    def test_technical_learning_does_not_accredit_education(self):
        topic = 'aprendizaje automático para clasificar imágenes satelitales'
        accepted, selected, facets, question = resolve(topic, reading(
            (topic, 'objeto', 'ciencia de la computación'),
            (topic, 'proposito', 'métodos de enseñanza y estudio')))
        self.assertNotIn(15, accepted)
        self.assertFalse({38, 44} & selected)
        self.assertIn(14, selected)
        self.assertFalse(any(f['dominio'] == 'métodos de enseñanza y estudio' for f in facets))
        self.assertFalse(question)

    def test_ai_technical_terms_are_not_educational_evidence(self):
        for phrase in (
            'aprendizaje federado',
            'transferencia de aprendizaje',
            'aprendizaje autosupervisado',
            'aprendizaje multimodal',
            'aprendizaje continuo',
            'aprendizaje por imitación',
            'aprendizaje de máquina',
            'deep learning',
            'reinforcement learning',
            'redes neuronales',
            'modelos de lenguaje',
            'inteligencia artificial',
            'IA',
            'visión por computador',
            'procesamiento de lenguaje natural',
        ):
            with self.subTest(phrase=phrase):
                self.assertFalse(education_evidence(phrase))

    def test_ai_terms_with_explicit_education_keep_evidence(self):
        for phrase in (
            'aprendizaje automático para enseñar matemáticas en secundaria',
            'aprendizaje automático para el aprendizaje de las matemáticas en primaria',
            'inteligencia artificial en educación',
            'modelos de lenguaje para docentes de secundaria',
        ):
            with self.subTest(phrase=phrase):
                self.assertTrue(education_evidence(phrase))

    def test_federated_learning_facet_is_rejected(self):
        topic = 'aprendizaje federado para diagnóstico médico distribuido'
        accepted, selected, facets, question = resolve(topic, reading(
            (topic, 'objeto', 'ciencia de la computación'),
            (topic, 'proposito', 'métodos de enseñanza y estudio')))
        self.assertNotIn(15, accepted)
        self.assertFalse({38, 44} & selected)
        self.assertFalse(any(f['dominio'] == 'métodos de enseñanza y estudio' for f in facets))
        self.assertFalse(question)

    def test_transfer_learning_facet_is_rejected(self):
        topic = 'transferencia de aprendizaje para clasificar imágenes médicas'
        accepted, selected, facets, question = resolve(topic, reading(
            (topic, 'objeto', 'ciencia de la computación'),
            (topic, 'proposito', 'métodos de enseñanza y estudio')))
        self.assertNotIn(15, accepted)
        self.assertFalse({38, 44} & selected)
        self.assertFalse(any(f['dominio'] == 'métodos de enseñanza y estudio' for f in facets))
        self.assertFalse(question)

    def test_technical_learning_with_explicit_teaching_keeps_education(self):
        topic = 'aprendizaje automático para enseñar matemáticas en secundaria'
        accepted, selected, facets, question = resolve(topic, reading(
            (topic, 'objeto', 'ciencia de la computación'),
            (topic, 'proposito', 'métodos de enseñanza y estudio')))
        self.assertIn(15, accepted)
        self.assertTrue({38, 44} & selected)
        self.assertTrue(any(f['dominio'] == 'métodos de enseñanza y estudio' for f in facets))

    def test_technical_learning_with_educational_learning_keeps_education(self):
        topic = 'aprendizaje automático para el aprendizaje de las matemáticas en primaria'
        accepted, selected, facets, question = resolve(topic, reading(
            (topic, 'objeto', 'ciencia de la computación'),
            (topic, 'proposito', 'métodos de enseñanza y estudio')))
        self.assertIn(15, accepted)
        self.assertTrue({38, 44} & selected)
        self.assertTrue(any(f['dominio'] == 'métodos de enseñanza y estudio' for f in facets))

    def test_language_models_for_teachers_keep_education(self):
        topic = 'modelos de lenguaje para docentes de secundaria'
        accepted, selected, facets, question = resolve(topic, reading(
            (topic, 'objeto', 'ciencia de la computación'),
            (topic, 'proposito', 'métodos de enseñanza y estudio')))
        self.assertIn(15, accepted)
        self.assertTrue({38, 44} & selected)
        self.assertTrue(any(f['dominio'] == 'métodos de enseñanza y estudio' for f in facets))

    def test_educational_metodo_in_ai_context_is_rejected(self):
        topic = 'aprendizaje federado para diagnóstico médico distribuido'
        accepted, selected, facets, question = resolve(topic, reading(
            (topic, 'objeto', 'medicina y salud'),
            (topic, 'metodo', 'métodos de enseñanza y estudio')))
        self.assertNotIn(15, accepted)
        self.assertFalse({38, 44} & selected)
        self.assertFalse(any(f['dominio'] == 'métodos de enseñanza y estudio' for f in facets))

    def test_case_024_still_rejects_education(self):
        topic = 'microplasticos como vectores de contaminantes en agua dulce'
        accepted, selected, facets, question = resolve(topic, reading(
            (topic, 'objeto', 'ciencias de la vida y biología'),
            (topic, 'proposito', 'métodos de enseñanza y estudio')))
        self.assertNotIn(15, accepted)
        self.assertFalse({38, 44} & selected)
        self.assertIn(41, selected)
        self.assertFalse(any(f['dominio'] == 'métodos de enseñanza y estudio' for f in facets))

    def test_compound_didactic_domain_preserves_its_subject_without_word_rules(self):
        for topic in ['enseñanza de fracciones', 'didáctica de estructuras algebraicas']:
            _, selected, facets, question = resolve(topic, reading(
                (topic, 'objeto', 'estudio y enseñanza de las matemáticas')))
            self.assertIn(19, selected)
            self.assertIn(42, selected)
            self.assertFalse(question)
            self.assertTrue(all(f['derivada_de'] == 'estudio y enseñanza de las matemáticas' for f in facets))

    def test_compound_domain_in_population_does_not_invent_subject(self):
        _, selected, _, _ = resolve('enfermería en estudiantes de educación matemática', reading(
            ('enfermería', 'objeto', 'enfermería'),
            ('educación matemática', 'poblacion', 'estudio y enseñanza de las matemáticas')))
        self.assertEqual(selected, {7})

    def test_physical_educational_resources_do_not_accredit_digital_specialty(self):
        _, selected, _, _ = resolve('materiales didácticos', reading(
            ('materiales didácticos', 'objeto', 'medios educativos (tecnología educativa)')))
        self.assertFalse(selected & {34, 47})
        _, selected, _, _ = resolve('plataformas digitales educativas', reading(
            ('plataformas digitales educativas', 'objeto', 'tecnología digital educativa')))
        self.assertEqual(selected, {34, 47})

    def test_astronomy_has_no_biology_fallback(self):
        _, selected, facets, question = resolve('evolución estelar', reading(
            ('evolución estelar', 'objeto', 'astronomía y astrofísica')))
        self.assertEqual(selected, set())
        self.assertFalse(question)
        self.assertEqual(facets[0]['relacion'], 'sin_correspondencia')

    def test_computing_does_not_accredit_analytics_or_education(self):
        _, selected, _, _ = resolve('interbloqueos en bases de datos', reading(
            ('interbloqueos en bases de datos', 'objeto', 'ciencia de la computación')))
        self.assertEqual(selected, {14})

    def test_analytics_still_has_its_own_positive_support(self):
        self.assertIn(32, resolve('modelado de datos', reading(
            ('modelado de datos', 'objeto', 'analítica de datos')))[1])

    def test_population_and_tools_do_not_add_programs(self):
        _, selected, _, _ = resolve('fracciones en enfermería con estadística', reading(
            ('fracciones', 'objeto', 'matemáticas'),
            ('enfermería', 'poblacion', 'enfermería'),
            ('estadística', 'herramienta', 'estadística (matemáticas estadísticas)')))
        self.assertEqual(selected, {19})

    def test_catalog_changes_do_not_manufacture_evidence(self):
        value = reading(('fracciones', 'objeto', 'matemáticas'))
        self.assertEqual(resolve('fracciones', value, {'areas': CATALOG['areas'], 'programas': [
            {'id': 999, 'nombre': 'Programa nuevo', 'areas': [21]}]})[1], set())
        self.assertEqual(resolve('fracciones', value, {'areas': CATALOG['areas'], 'programas': [
            {'id': 19, 'nombre': 'licenciatura en matemáticas', 'areas': []}]})[1], set())

    def test_ids_can_change_without_changing_support(self):
        catalog = {'areas': [{'id': 900, 'nombre': '510 matemáticas'}], 'programas': [
            {'id': 800, 'nombre': 'LICENCIATURA EN MATEMÁTICAS', 'areas': [900]}]}
        self.assertEqual(resolve('fracciones', reading(('fracciones', 'objeto', 'matemáticas')), catalog)[:2], ({900}, {800}))

    def test_missing_content_is_retained_and_uncovered(self):
        _, _, facets, _ = resolve('fracciones y otro objeto', reading(('fracciones', 'objeto', 'matemáticas')))
        self.assertEqual(uncovered_facets(facets, {21}, {19})[-1]['texto'], 'fracciones y otro objeto')

    def test_shared_area_does_not_hide_missing_program_support(self):
        _, _, facets, _ = resolve('fracciones', reading(('fracciones', 'objeto', 'matemáticas')))
        self.assertTrue(uncovered_facets(facets, {21}, {32}))

    def test_invented_evidence_and_unknown_domain_are_rejected(self):
        for value in [reading(('otra frase', 'objeto', 'matemáticas')),
                      reading(('fracciones', 'objeto', 'dominio inventado'))]:
            with self.assertRaises(ValueError):
                resolve('fracciones', value)


class DisciplinaryFlowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.env = patch.dict(os.environ, {'AGENT_CATALOG_SNAPSHOT': str(PATH)})
        self.env.start()
        self.runtime = AgentRuntime()
        self.runtime.classification_mode = 'stable'
        self.runtime.classify = AsyncMock()
        self.runtime.completion = AsyncMock()
        self.details = {}
        self.token = analysis.set(self.details)

    async def asyncTearDown(self):
        analysis.reset(self.token)
        self.env.stop()

    async def query(self, topic, value, prompt=None):
        self.runtime.classify.return_value = Intent(tipo='buscar_literatura', tema=topic, idioma='es')
        self.runtime.completion.return_value = SimpleNamespace(choices=[SimpleNamespace(
            finish_reason='tool_calls', message=SimpleNamespace(tool_calls=[SimpleNamespace(
                function=SimpleNamespace(name='verify_relevance', arguments=value.model_dump_json()))]))])
        return await self.runtime.run(QueryRequest(prompt=prompt or topic))

    async def test_teaching_full_flow_preserves_both_programs(self):
        result = await self.query('enseñanza de fracciones', reading(
            ('fracciones', 'objeto', 'matemáticas'),
            ('enseñanza de fracciones', 'proposito', 'métodos de enseñanza y estudio')))
        self.assertEqual(result['estado'], 'ok', result)
        ids = {p['id'] for p in result['programas_seleccionados']}
        self.assertIn(19, ids)
        self.assertTrue(ids & {38, 44})
        self.assertTrue(any(row['plataforma_id'] is not None for row in result['busquedas']))

    async def test_rejected_educational_facet_is_traced(self):
        topic = 'microplasticos como vectores de contaminantes en agua dulce'
        result = await self.query(topic, reading(
            (topic, 'objeto', 'ciencias de la vida y biología'),
            (topic, 'proposito', 'métodos de enseñanza y estudio')))
        self.assertEqual(self.details['facetas_rechazadas_por_evidencia'], [{
            'texto': topic, 'rol': 'proposito', 'dominio': 'métodos de enseñanza y estudio'}])
        self.assertNotIn(15, self.details['verificacion_pertinencia']['areas'])
        self.assertFalse({38, 44} & set(self.details['verificacion_pertinencia']['programas']))
        self.assertNotIn(38, {p['id'] for p in result.get('programas_seleccionados', [])})

    async def test_rejected_educational_metodo_is_traced(self):
        topic = 'microplasticos como vectores de contaminantes en agua dulce'
        result = await self.query(topic, reading(
            (topic, 'objeto', 'ciencias de la vida y biología'),
            (topic, 'metodo', 'métodos de enseñanza y estudio')))
        self.assertEqual(self.details['facetas_rechazadas_por_evidencia'], [{
            'texto': topic, 'rol': 'metodo', 'dominio': 'métodos de enseñanza y estudio'}])
        self.assertNotIn(15, self.details['verificacion_pertinencia']['areas'])
        self.assertFalse({38, 44, 51} & set(self.details['verificacion_pertinencia']['programas']))
        self.assertNotIn(38, {p['id'] for p in result.get('programas_seleccionados', [])})

    async def test_weak_explicit_destination_does_not_require_context_for_clear_topic(self):
        result = await self.query('fracciones', reading(('fracciones', 'objeto', 'matemáticas')),
                                  'Fracciones para Enfermería')
        self.assertEqual(result['estado'], 'ok', result)
        self.assertEqual(self.details['omision_plataformas'], 'destinatario_sin_correspondencia')
        self.assertEqual(self.details['estado_consulta']['programas'], [7])
        self.assertEqual(result['programas_seleccionados'], [])

    async def test_no_catalog_support_does_not_blame_user_context(self):
        result = await self.query('evolución estelar', reading(
            ('evolución estelar', 'objeto', 'astronomía y astrofísica')))
        self.assertEqual(result['estado'], 'ok', result)
        self.assertEqual(self.details['omision_plataformas'], 'sin_correspondencia_disciplinar')
        self.assertEqual(result['programas_seleccionados'], [])

    async def test_supported_method_cannot_replace_unverified_research_object(self):
        topic = 'efectos negativos y positivos de la energia nuclear'
        result = await self.query(topic, reading(
            (topic, 'objeto', 'enseñanza y educación en ciencias naturales'),
            (topic, 'metodo', 'ciencias de la vida y biología')))
        self.assertEqual(result['estado'], 'ok')
        self.assertTrue(result['busquedas'])
        self.assertEqual(result['programas_seleccionados'], [])
        self.assertTrue(all(row['plataforma_id'] is None for row in result['busquedas']))

    async def test_explicit_program_without_journals_is_retained_only_in_state(self):
        result = await self.query('diseño de puentes', reading(
            ('diseño de puentes', 'objeto', 'ingeniería civil')),
            'Diseño de puentes para Tecnología en Obras Civiles')
        self.assertEqual(result['estado'], 'ok', result)
        self.assertEqual(self.details['estado_consulta']['programas'], [28])
        self.assertEqual(result['programas_seleccionados'], [])
