from django.test import SimpleTestCase

from apps.agent.chat_serializers import AgentResultSerializer
from .test_chat import GOOD


class SearchContractTests(SimpleTestCase):
    def test_three_distinct_queries_on_one_platform_are_accepted(self):
        data = {**GOOD, 'busquedas': [{**GOOD['busquedas'][0], 'cadena': f'tema {index}'} for index in range(3)]}
        serializer = AgentResultSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_four_queries_are_rejected_even_when_platform_labels_differ(self):
        for platform_id in (None, 3):
            data = {**GOOD, 'busquedas': [{**GOOD['busquedas'][0], 'plataforma_id': platform_id,
                                        'plataforma': f'Nombre {index}'} for index in range(4)]}
            serializer = AgentResultSerializer(data=data)
            self.assertFalse(serializer.is_valid())
            self.assertIn('tres cadenas', str(serializer.errors))
