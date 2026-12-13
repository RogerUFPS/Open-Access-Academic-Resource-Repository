import json
import os
import runpy
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(ROOT / "src"))

from biblioteca_agent.catalog import load_snapshot


def run_tool(name, payload):
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(ROOT / "src")
    environment["AGENT_CATALOG_SNAPSHOT"] = str(
        ROOT / "tests" / "fixtures" / "catalog.json"
    )
    environment.pop("AGENT_BACKEND_SNAPSHOT_URL", None)
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / f"{name}.py"), "--json", json.dumps(payload)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        env=environment,
    )
    if not result.stdout.strip():
        raise AssertionError(f"{name} no emitió JSON. stderr={result.stderr}")
    return result.returncode, json.loads(result.stdout)


class ScriptContractTests(unittest.TestCase):
    def test_normalization_is_canonical(self):
        code, body = run_tool("normalize_text", {"texto": "  Educación, IA  "})
        self.assertEqual(code, 0)
        self.assertEqual(body, {"prompt_normalizado": "educacion ia"})

    def test_catalog_and_relations(self):
        self.assertIn("programas", run_tool("get_academic_programs", {})[1])
        body = run_tool("get_areas_from_program", {"programas": [12]})[1]
        self.assertEqual(body["programas"][0]["programa_id"], 12)

    def test_syntax_does_not_invent_templates(self):
        body = run_tool("get_valid_sintaxis", {"plataformas": [3, 5]})[1]
        by_id = {item["plataforma_id"]: item for item in body["sintaxis"]}
        self.assertEqual(by_id[3]["campos"]["title"]["plantilla"], "ti({})")
        self.assertIsNone(by_id[5]["campos"]["title"]["plantilla"])
        self.assertIsNone(by_id[3]["frase_exacta"])

    def test_syntax_defaults_allow_boolean_operators_except_for_explicit_limits(self):
        handler = runpy.run_path(str(SCRIPTS / "get_valid_sintaxis.py"))["handler"]
        with patch.dict(handler.__globals__, {"load_snapshot": lambda: {"plataformas": [
            {"id": 1, "valid_sintaxis": None},
            {"id": 2, "valid_sintaxis": {"fields": {"title": "ti({})"}}},
            {"id": 3, "valid_sintaxis": {"booleans": ["AND", "OR"], "parenthesis": False}},
            {"id": 4, "valid_sintaxis": {"booleans": []}},
        ]}}):
            rows = handler({"plataformas": [1, 2, 3, 4]})["sintaxis"]
        self.assertEqual(rows[0]["operadores"], {"AND": True, "OR": True, "NOT": True})
        self.assertTrue(rows[0]["parentesis"])
        self.assertTrue(all(field["plantilla"] is None for field in rows[0]["campos"].values()))
        self.assertEqual(rows[1]["operadores"], rows[0]["operadores"])
        self.assertEqual(rows[1]["campos"]["title"]["plantilla"], "ti({})")
        self.assertIsNone(rows[1]["campos"]["year"]["plantilla"])
        self.assertFalse(rows[2]["operadores"]["NOT"])
        self.assertFalse(rows[2]["parentesis"])
        self.assertFalse(any(rows[3]["operadores"].values()))

    def test_platform_filter_ids(self):
        code, body = run_tool(
            "get_platforms_related_to_programs",
            {"programas": [12], "filtros": {"1": ["es"], "3": "2020-2025"}},
        )
        self.assertEqual(code, 0)
        self.assertTrue(body["plataformas"])

    def test_unknown_id_is_error(self):
        code, body = run_tool("get_areas_from_program", {"programas": [9999]})
        self.assertEqual(code, 2)
        self.assertIn("error", body)

    def test_yake_returns_normalized_relevance(self):
        code, body = run_tool("yake_extract_keywords", {
            "prompt_normalizado": "inteligencia artificial aplicada a educacion",
            "texto_unificado": "aprendizaje automatico educacion tecnologia",
            "idioma_texto": "es",
            "umbral_relevancia": 0,
            "excluir_genericas": True,
        })
        self.assertEqual(code, 0)
        self.assertTrue(body["palabras_clave"])
        self.assertTrue(all(0 <= item["relevancia"] <= 1 for item in body["palabras_clave"]))
        self.assertTrue(all(item["origen"] == "prompt" and "aprendizaje" not in item["termino"]
                            for item in body["palabras_clave"]))


class ResponseContractTests(unittest.TestCase):
    def test_final_response_rejects_generic_justification_shape_errors(self):
        from biblioteca_agent.runtime import AgentRuntime

        valid = {
            "estado": "ok",
            "mensaje": None,
            "programas_seleccionados": [{
                "id": 12,
                "nombre": "Ingeniería de Sistemas",
                "puntuacion": 0.8,
                "razon": "Coincide con inteligencia artificial y educación.",
            }],
            "busquedas": [{
                "plataforma_id": 3,
                "plataforma": "Ejemplo",
                "cadena": "educacion AND tecnologia",
                "justificacion": "Tiene revistas relacionadas y admite AND.",
            }],
            "filtros_no_aplicados": [],
        }
        self.assertEqual(AgentRuntime.parse_final(json.dumps(valid))["estado"], "ok")
        valid["busquedas"][0]["justificacion"] = ""
        with self.assertRaises(ValueError):
            AgentRuntime.parse_final(json.dumps(valid))

    def test_final_response_rejects_empty_success(self):
        from biblioteca_agent.runtime import AgentRuntime

        empty_success = {
            "estado": "ok",
            "mensaje": None,
            "programas_seleccionados": [],
            "busquedas": [],
            "filtros_no_aplicados": [],
        }
        with self.assertRaises(ValueError):
            AgentRuntime.parse_final(json.dumps(empty_success))


class ModelConfigurationTests(unittest.TestCase):
    def test_requests_only_accept_model_served_by_replica(self):
        from biblioteca_agent.contracts import QueryRequest
        from biblioteca_agent.model import model

        self.assertEqual(
            QueryRequest(prompt="buscar sobre educación").model_name,
            "qwen",
        )
        for name in model.public_names:
            with self.subTest(model_name=name):
                self.assertEqual(
                    QueryRequest(prompt="buscar sobre educación", model_name=name).model_name,
                    name,
                )
        with self.assertRaises(ValueError):
            QueryRequest(prompt="buscar sobre educación", model_name="llama")

    def test_model_status_never_exposes_endpoint_or_secret_values(self):
        from biblioteca_agent.model import model

        serialized = json.dumps(model.status())
        self.assertNotIn("private.example", serialized)
        self.assertNotIn("secret-value", serialized)

    def test_replica_exposes_exactly_one_model(self):
        from biblioteca_agent.model import model

        self.assertEqual(model.name, "qwen")
        self.assertEqual(model.public_names[0], "qwen")


class InferenceAdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_classifier_uses_forced_structured_tool(self):
        from biblioteca_agent.contracts import QueryRequest
        from biblioteca_agent.runtime import AgentRuntime

        tool_call = SimpleNamespace(
            id="call-rag-1",
            function=SimpleNamespace(
                name="classify_intent",
                arguments=json.dumps({"tipo": "buscar_literatura", "tema": "educacion", "idioma": "es", "filtros": [],
                    "requiere_aclaracion": False, "aclaracion": "", "aspecto_aclaracion": ""}),
            ),
        )
        valid_result = {
            "estado": "ok",
            "mensaje": None,
            "programas_seleccionados": [{
                "id": 12,
                "nombre": "Ingeniería de Sistemas",
                "puntuacion": 0.8,
                "razon": "Coincide con el tema solicitado.",
            }],
            "busquedas": [{
                "plataforma_id": 3,
                "plataforma": "Scopus",
                "cadena": "educacion AND tecnologia",
                "justificacion": "Cubre el programa y admite el operador AND.",
            }],
            "filtros_no_aplicados": [],
        }
        create = AsyncMock(side_effect=[
            SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                content="",
                tool_calls=[tool_call],
            ))]),
            SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                content=json.dumps(valid_result),
                tool_calls=[],
            ))]),
        ])
        runtime = AgentRuntime.__new__(AgentRuntime)
        client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create))
        )
        runtime.client_for = lambda _model: client
        runtime.runtime_prompt = "Prompt de prueba"

        result = await runtime.classify("buscar sobre educación", {"filtros": []})

        self.assertEqual(result.tipo, "buscar_literatura")
        from biblioteca_agent.model import model

        self.assertEqual(create.await_args_list[0].kwargs["model"], model.served_model)
        self.assertEqual(create.await_count, 1)
        self.assertEqual(create.await_args.kwargs["tool_choice"]["function"]["name"], "classify_intent")


class ConcurrencyTests(unittest.IsolatedAsyncioTestCase):
    async def test_saturated_replica_returns_retryable_429(self):
        from biblioteca_agent import api
        from fastapi import HTTPException

        previous_slots = api.runtime.request_slots
        api.runtime.request_slots = api.asyncio.Semaphore(1)
        await api.runtime.request_slots.acquire()
        try:
            with patch.object(api, "settings", SimpleNamespace(concurrency_wait_seconds=0.05)):
                with self.assertRaises(HTTPException) as raised:
                    await api.run_query(api.QueryRequest(prompt="buscar sobre educación"))
            self.assertEqual(raised.exception.status_code, 429)
            self.assertEqual(raised.exception.headers["Retry-After"], "1")
        finally:
            api.runtime.request_slots.release()
            api.runtime.request_slots = previous_slots


class CatalogApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_health_is_dependency_free(self):
        from biblioteca_agent.api import health

        self.assertEqual(await health(), {"status": "healthy"})

    async def test_catalog_summary_reports_active_source(self):
        from biblioteca_agent.api import catalog_summary

        with patch.dict(os.environ, {
            "AGENT_BACKEND_SNAPSHOT_URL": "",
            "AGENT_CATALOG_SNAPSHOT": str(ROOT / "tests" / "fixtures" / "catalog.json"),
        }, clear=False):
            result = await catalog_summary()
        self.assertEqual(result["fuente"], "archivo_configurado")
        self.assertEqual(result["conteos"]["programas"], 2)
        self.assertTrue(result["plataformas"])


class BackendSnapshotRepositoryTests(unittest.TestCase):
    def test_missing_catalog_never_falls_back_to_example(self):
        from biblioteca_agent.catalog import load_snapshot
        with patch.dict(os.environ, {"AGENT_CATALOG_SNAPSHOT": "", "AGENT_BACKEND_SNAPSHOT_URL": ""}):
            with self.assertRaises(ValueError):
                load_snapshot()

    def test_backend_snapshot_is_downloaded_once_and_shared_from_disk_cache(self):
        payload = (ROOT / "tests" / "fixtures" / "catalog.json").read_bytes()

        class Handler(BaseHTTPRequestHandler):
            calls = 0

            def do_GET(self):
                type(self).calls += 1
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.send_header("ETag", '"snapshot-test"')
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, _format, *_args):
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        data_root = ROOT / "data"
        data_root.mkdir(exist_ok=True)
        try:
            with tempfile.TemporaryDirectory(dir=data_root) as directory:
                cache_path = Path(directory) / "snapshot.json"
                environment = {
                    "AGENT_CATALOG_SNAPSHOT": "",
                    "AGENT_BACKEND_SNAPSHOT_URL": (
                        f"http://127.0.0.1:{server.server_port}/api/agent/v1/snapshot/"
                    ),
                    "AGENT_BACKEND_CACHE_PATH": str(cache_path),
                    "AGENT_BACKEND_CACHE_TTL": "300",
                }
                with patch.dict(os.environ, environment, clear=False):
                    first = load_snapshot()
                    second = load_snapshot()
                self.assertEqual(first, second)
                self.assertEqual(Handler.calls, 1)
                self.assertTrue(cache_path.exists())
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
