"""El RAG recibido no reemplaza la solicitud ni cruza conversaciones."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from pydantic import ValidationError
from biblioteca_agent.contracts import QueryRequest
from biblioteca_agent.runtime import AgentRuntime, Intent


EXAMPLE = {"id": "example", "revision_id": 1, "stage": "clarification", "scope": "general",
           "language": "es", "prompt": "Otra consulta", "context": {},
           "respuesta": {"mensaje": "Pedir el propósito"}, "notas": "No inventar contexto.", "similarity": 0.94}


class RagContextTests(unittest.IsolatedAsyncioTestCase):
    def test_obsolete_index_cleanup_preserves_unrelated_agent_data(self):
        import tempfile
        from pathlib import Path
        from biblioteca_agent.legacy_cleanup import remove_legacy_rag_indexes
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("rag.sqlite3", "rag.sqlite3-wal", "rag.sqlite3-shm", "active-model.json", "catalog.json"):
                (root/name).write_text("fixture")
            remove_legacy_rag_indexes([root/"rag.sqlite3"])
            self.assertEqual(sorted(p.name for p in root.iterdir()), ["active-model.json", "catalog.json"])
    def test_examples_are_bounded_and_metadata_is_validated(self):
        with self.assertRaises(ValidationError):
            QueryRequest(prompt="Consulta", rag_examples=[EXAMPLE]*4)
        with self.assertRaises(ValidationError):
            QueryRequest(prompt="Consulta", rag_examples=[{**EXAMPLE, "similarity": float("nan")}])
        first = QueryRequest(prompt="Primera consulta", rag_examples=[EXAMPLE])
        second = QueryRequest(prompt="Segunda consulta")
        self.assertEqual(len(first.rag_examples), 1)
        self.assertEqual(second.rag_examples, [])

    async def test_behavioral_response_does_not_force_classifier_type_or_copy_context(self):
        runtime = AgentRuntime()
        intent = Intent(tipo="buscar_literatura", tema="fermentación microbiana", idioma="es")
        result = SimpleNamespace(choices=[SimpleNamespace(finish_reason="tool_calls", message=SimpleNamespace(
            tool_calls=[SimpleNamespace(function=SimpleNamespace(name="classify_intent", arguments=intent.model_dump_json()))]))])
        create = AsyncMock(return_value=result)
        runtime.client_for = lambda _: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        output = await runtime.classify("fermentación microbiana", {"rag": [EXAMPLE]})
        self.assertEqual(output.tema, "fermentación microbiana")
        self.assertEqual(output.tipo, "buscar_literatura")
        self.assertIn('"prompt_actual": "fermentación microbiana"', create.await_args.kwargs["messages"][1]["content"])
