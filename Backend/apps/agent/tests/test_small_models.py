import importlib
import uuid
from types import SimpleNamespace

from django.apps import apps
from django.test import TestCase

from apps.agent.chat_serializers import SwitchModelSerializer
from apps.agent.models import AgentState, ChatTurn, Conversation


class SmallModelTests(TestCase):
    def test_only_three_current_models_can_be_selected(self):
        for name in ("qwen", "qwen3", "qwen35"):
            self.assertTrue(SwitchModelSerializer(data={"model": name}).is_valid())
        for name in ("glm", "llama", "qwen3:8b", "unknown"):
            self.assertFalse(SwitchModelSerializer(data={"model": name}).is_valid())

    def test_retired_selection_is_reset_without_rewriting_history(self):
        AgentState.objects.create(active_model="llama", pending_model="glm", phase="error", source_drained=True)
        conversation = Conversation.objects.create(access_digest="a" * 64)
        turn = ChatTurn.objects.create(conversation=conversation, client_message_id=uuid.uuid4(),
                                       sequence=1, prompt="Consulta anterior", prompt_key="b" * 64,
                                       model_name="llama", status="completed")
        migrate = importlib.import_module("apps.agent.migrations.0002_small_models")
        migrate.reset_retired_models(apps, SimpleNamespace(connection=SimpleNamespace(alias="default")))
        state = AgentState.objects.get(pk=1)
        self.assertEqual((state.active_model, state.pending_model, state.phase), ("qwen", "", "ready"))
        self.assertFalse(state.source_drained)
        turn.refresh_from_db()
        self.assertEqual(turn.model_name, "llama")
