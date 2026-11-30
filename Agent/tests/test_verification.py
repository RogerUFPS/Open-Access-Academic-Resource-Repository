"""Regresiones del contrato de pertinencia, sin ejecutar un modelo."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from biblioteca_agent.verification import DirectVerdict, decode_verdict, uncovered_facets
from biblioteca_agent.runtime import AgentRuntime, Intent
from biblioteca_agent.request_context import analysis

AREAS = [{'id': 1, 'nombre': '500 ciencias naturales y matemáticas'},
         {'id': 2, 'nombre': '510 matemáticas'}, {'id': 3, 'nombre': '371.3 métodos de enseñanza y estudio'}]
PROGRAMS = [{'id': 11, 'nombre': 'Matemáticas', 'areas': [1, 2]},
            {'id': 12, 'nombre': 'Pedagogía', 'areas': [3]},
            {'id': 13, 'nombre': 'Minas', 'areas': [1]}]


class VerdictTests(unittest.TestCase):
    def test_general_area_does_not_accredit_specific_program(self):
        v = DirectVerdict(facetas=[{'texto': 'atmósferas de exoplanetas', 'areas': ['ciencias naturales y matemáticas']}], programas=['Minas'])
        a, p, f = decode_verdict(v, 'atmósferas de exoplanetas', AREAS, PROGRAMS)
        self.assertEqual((a, p), (set(), set()))
        self.assertEqual(f[0]['relacion'], 'sin_correspondencia')

    def test_subject_and_didactics_preserve_two_facets(self):
        v = DirectVerdict(facetas=[{'texto': 'fracciones', 'areas': ['matemáticas']},
            {'texto': 'enseñanza de fracciones', 'areas': ['métodos de enseñanza y estudio']}], programas=['Matemáticas', 'Pedagogía'])
        a, p, f = decode_verdict(v, 'enseñanza de fracciones', AREAS, PROGRAMS)
        self.assertEqual((a, p), ({2, 3}, {11, 12}))
        self.assertTrue(all(x['areas'] for x in f))

    def test_shared_area_does_not_select_unapproved_program(self):
        v = DirectVerdict(facetas=[{'texto': 'geometría', 'areas': ['matemáticas']}], programas=['Matemáticas'])
        extra = {'id': 14, 'nombre': 'Analítica', 'areas': [2]}
        self.assertEqual(decode_verdict(v, 'geometría', AREAS, PROGRAMS + [extra])[1], {11})

    def test_missing_topic_is_explicit_partial_coverage(self):
        v = DirectVerdict(facetas=[{'texto': 'fracciones', 'areas': ['matemáticas']}], programas=['Matemáticas'])
        self.assertEqual(decode_verdict(v, 'enseñanza de fracciones', AREAS, PROGRAMS)[2][-1]['relacion'], 'sin_correspondencia')

    def test_parent_cannot_invent_support_absent_from_all_specific_facets(self):
        v = DirectVerdict(facetas=[
            {'texto': 'objeto y método', 'areas': ['matemáticas', 'métodos de enseñanza y estudio']},
            {'texto': 'objeto', 'areas': ['matemáticas']},
            {'texto': 'método', 'areas': ['matemáticas']}], programas=['Pedagogía'])
        a, p, f = decode_verdict(v, 'objeto y método', AREAS, PROGRAMS)
        self.assertEqual(a, {2})
        self.assertEqual(p, set())

    def test_partial_fragment_does_not_override_unexamined_remainder(self):
        v = DirectVerdict(facetas=[
            {'texto': 'objeto y método en niños', 'areas': ['matemáticas', 'métodos de enseñanza y estudio']},
            {'texto': 'objeto', 'areas': ['matemáticas']},
            {'texto': 'método', 'areas': ['matemáticas']}], programas=['Pedagogía'])
        self.assertIn(3, decode_verdict(v, 'objeto y método en niños', AREAS, PROGRAMS)[0])

    def test_partial_disciplinary_coverage_cannot_be_hidden_by_shared_text(self):
        facets = [{'texto': 'enseñanza de fracciones', 'areas': [2, 3], 'relacion': 'directa'}]
        self.assertEqual(uncovered_facets(facets, {3}), facets)
        self.assertEqual(uncovered_facets(facets, {2, 3}), [])

    def test_unknown_name_and_fabricated_fragment_are_rejected(self):
        for text, name in [('geometría', 'Programa inventado'), ('biología', 'Matemáticas')]:
            v = DirectVerdict(facetas=[{'texto': text, 'areas': ['matemáticas']}], programas=[name])
            with self.assertRaises(ValueError):
                decode_verdict(v, 'geometría', AREAS, PROGRAMS)


class VerifierTests(unittest.IsolatedAsyncioTestCase):
    async def test_intent_classifier_is_not_conditioned_on_catalog_supply(self):
        runtime = AgentRuntime()
        value = Intent(tipo='buscar_literatura', tema='fracciones', idioma='es')
        runtime.completion = AsyncMock(return_value=SimpleNamespace(choices=[SimpleNamespace(
            finish_reason='tool_calls', message=SimpleNamespace(tool_calls=[SimpleNamespace(
                function=SimpleNamespace(name='classify_intent', arguments=value.model_dump_json()))]))]))
        await runtime.classify('fracciones', {'areas': AREAS, 'programas': PROGRAMS, 'menciones_programas': []})
        args = runtime.completion.call_args.kwargs
        sent = json.loads(args['messages'][1]['content'])['evidencia']
        self.assertNotIn('areas', sent)
        self.assertNotIn('programas', sent)
        schema = args['tools'][0]['function']['parameters']['properties']
        self.assertNotIn('areas_implicitas', schema)

    async def test_interpretation_receives_user_focus_but_not_catalog(self):
        runtime = AgentRuntime()
        response = SimpleNamespace(choices=[SimpleNamespace(finish_reason='tool_calls', message=SimpleNamespace(tool_calls=[SimpleNamespace(function=SimpleNamespace(name='verify_relevance', arguments=json.dumps({'aspectos':[{'texto':'fracciones','rol':'objeto','dominio':'matemáticas'}]})))]))])
        runtime.completion = AsyncMock(return_value=response)
        details = {'programas_consultados': [{'id': 11, 'nombre': 'Matemáticas'}]}
        token = analysis.set(details)
        try:
            self.assertEqual(await runtime.verify_stable('fracciones', AREAS, [{'id':11,'nombre':'licenciatura en matemáticas','areas':[2]}]), ({2}, {11}))
            args = runtime.completion.call_args.kwargs
            self.assertEqual(set(json.loads(args['messages'][1]['content'])), {'tema', 'dominios', 'enfoque_solicitado'})
            self.assertEqual(json.loads(args['messages'][1]['content'])['enfoque_solicitado'], ['Matemáticas'])
            self.assertNotIn('destinatarios', args['messages'][1]['content'])
            self.assertNotIn('programas', json.dumps(args['tools']))
            options = args['tools'][0]['function']['parameters']['$defs']['ResearchAspect']['properties']['texto']['enum']
            self.assertEqual(options, ['fracciones'])
            self.assertNotIn('razon', json.dumps(args['tools']))
            response.choices[0].finish_reason = 'length'
            with self.assertRaises(ValueError):
                await runtime.verify_stable('fracciones', AREAS, PROGRAMS)
            self.assertEqual(details['error_verificacion'], 'limite_tokens')
        finally:
            analysis.reset(token)
