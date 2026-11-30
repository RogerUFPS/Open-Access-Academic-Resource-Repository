import importlib.util
import json
from pathlib import Path
import unittest
import subprocess
import sys
import tempfile

ROOT = Path(__file__).parent / 'evaluation'
spec = importlib.util.spec_from_file_location('evaluation_scoring', ROOT / 'scoring.py')
scoring = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scoring)


class EvaluationTests(unittest.TestCase):
    def test_replay_evaluates_without_backend_or_provider(self):
        row = {'id': 'd01', 'respuesta': {'estado': 'ok', 'programas_seleccionados': [
            {'nombre': 'Ingeniería de Sistemas'}, {'nombre': 'Ingeniería Mecánica'}],
            'busquedas': [{'cadena': 'intrusiones y aprendizaje automatico'}]}, 'analisis': {}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'responses.jsonl'
            path.write_text(json.dumps(row) + '\n')
            result = subprocess.run([sys.executable, str(ROOT / 'run.py'), '--replay', str(path)],
                                    capture_output=True, text=True, check=True)
        self.assertFalse(json.loads(result.stdout)['cumple_referencia'])

    def test_live_calls_require_an_explicit_flag(self):
        result = subprocess.run([sys.executable, str(ROOT / 'run.py')], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('--live', result.stderr)

    def test_correct_program_does_not_hide_incorrect_additions(self):
        case = {'tipo': 'pertinente', 'estados': ['ok'], 'requeridos': [['sistemas']], 'prohibidos': ['mecánica']}
        response = {'estado': 'ok', 'programas_seleccionados': [{'nombre': 'Sistemas'}, {'nombre': 'Mecánica'}]}
        result = scoring.score(case, response, {})
        self.assertFalse(result['cumple_referencia'])
        self.assertEqual(result['programas_improcedentes'], 1)

    def test_topic_and_unapplied_constraints_are_evaluated(self):
        case = {'tipo': 'pertinente', 'estados': ['ok'], 'conceptos_requeridos': ['niños'],
                'filtros_no_aplicados_requeridos': ['excluir: en']}
        response = {'estado': 'ok', 'programas_seleccionados': [], 'busquedas': [{'cadena': 'ansiedad'}]}
        result = scoring.score(case, response, {})
        self.assertIn('concepto_perdido:niños', result['fallos'])
        self.assertIn('restriccion_omitida:excluir: en', result['fallos'])

    def test_corpus_has_disjoint_groups_and_no_cross_group_sessions(self):
        cases = json.loads((ROOT / 'cases.json').read_text())['casos']
        self.assertEqual(len({c['id'] for c in cases}), len(cases))
        self.assertEqual({c['grupo'] for c in cases}, {'ajuste', 'reservado'})
        for session in {c.get('sesion') for c in cases} - {None}:
            self.assertEqual(len({c['grupo'] for c in cases if c.get('sesion') == session}), 1)

    def test_metrics_separate_false_positive_and_unnecessary_refusal(self):
        case = {'tipo': 'sin_cobertura', 'estados': ['informacion_insuficiente'], 'sin_programas': True}
        response = {'estado': 'ok', 'programas_seleccionados': [{'nombre': 'Programa'}]}
        self.assertTrue(scoring.score(case, response, {})['falso_positivo_fuera_cobertura'])
        self.assertFalse(scoring.score(case, response, {})['cumple_referencia'])
        case = {'tipo': 'pertinente', 'estados': ['ok'], 'requeridos': [['matemáticas']]}
        response = {'estado': 'informacion_insuficiente', 'programas_seleccionados': []}
        self.assertTrue(scoring.score(case, response, {})['rechazo_innecesario'])

    def test_clarification_must_specify_missing_context(self):
        case = {'tipo': 'ambiguo', 'estados': ['informacion_insuficiente'],
                'mensaje_requerido': ['enfermería', 'aplicación', 'contexto']}
        response = {'estado': 'informacion_insuficiente', 'programas_seleccionados': [],
                    'mensaje': 'Necesito más contexto.'}
        self.assertFalse(scoring.score(case, response, {})['cumple_referencia'])
        response['mensaje'] = 'Para Enfermería, indique la aplicación y el contexto.'
        self.assertTrue(scoring.score(case, response, {})['cumple_referencia'])
