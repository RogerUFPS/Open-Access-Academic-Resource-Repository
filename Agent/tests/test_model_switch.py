"""Exclusión de consultas, salida del proceso anterior y recuperación de fallos."""
import asyncio
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import HTTPException

from biblioteca_agent import api, inference
from biblioteca_agent.contracts import QueryRequest
from biblioteca_agent.model import model, models
from biblioteca_agent.profiles import read_profiles, router_preset


class ReplacementTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.original = model.definition
        self.registry = patch.dict(models, {"qwen35": replace(self.original, name="qwen35", aliases=("qwen35",), served_model="test-qwen35")})
        self.registry.start()
        self.directory = tempfile.TemporaryDirectory()
        self.controller = inference.InferenceController()
        self.controller.enabled = True
        self.controller.state_path = Path(self.directory.name) / "active.json"
        self.controller.state_path.write_text(json.dumps({"model": self.original.name}))

    async def asyncTearDown(self):
        model.select(self.original)
        self.registry.stop()
        self.directory.cleanup()

    def transport(self, handler):
        return patch.object(self.controller, "client", side_effect=lambda: httpx.AsyncClient(
            base_url="http://router", transport=httpx.MockTransport(handler)))

    async def test_waits_for_old_process_exit_before_loading_and_persists_selection(self):
        events, polls = [], 0
        old, new = self.original.served_model, "test-qwen35"
        def handler(request):
            nonlocal polls
            if request.method == "GET":
                polls += 1
                state = "loaded" if polls < 3 else "unloaded"
                events.append(("old_status", state))
                return httpx.Response(200, json={"data": [
                    {"id": old, "status": {"value": state}},
                    {"id": new, "status": {"value": "loaded" if polls > 3 else "unloaded"}}]})
            events.append((request.url.path, json.loads(request.content)["model"]))
            return httpx.Response(200, json={"success": True})
        with self.transport(handler), patch("biblioteca_agent.inference.asyncio.sleep", new_callable=AsyncMock):
            await self.controller.replace("qwen35")
        self.assertLess(events.index(("old_status", "unloaded")), events.index(("/models/load", new)))
        self.assertEqual([e for e in events if e[0] == "/models/unload"], [("/models/unload", old)])
        self.assertEqual(model.name, "qwen35")
        self.assertTrue(self.controller.loaded)
        self.assertEqual(self.controller.saved_model(), "qwen35")

    async def test_failed_load_keeps_public_selection_and_can_restore_old_model(self):
        loaded, fail = False, True
        old, new = self.original.served_model, "test-qwen35"
        def handler(request):
            nonlocal loaded
            if request.method == "POST":
                loaded = True
                return httpx.Response(200, json={"success": True})
            return httpx.Response(200, json={"data": [
                {"id": old, "status": {"value": "loaded" if loaded and not fail else "unloaded"}},
                {"id": new, "status": {"value": "unloaded", "failed": loaded and fail}}]})
        with self.transport(handler), patch("biblioteca_agent.inference.asyncio.sleep", new_callable=AsyncMock):
            with self.assertRaises(RuntimeError):
                await self.controller.replace("qwen35")
            self.assertFalse(self.controller.loaded)
            self.assertEqual(model.name, self.original.name)
            self.assertEqual(self.controller.saved_model(), self.original.name)
            fail, loaded = False, False
            await self.controller.replace(self.original.name)
            self.assertTrue(self.controller.loaded)
            self.assertIsNone(self.controller.error)

    async def test_retry_with_target_already_loaded_does_not_spawn_again(self):
        calls = []
        def handler(request):
            calls.append(request.method)
            return httpx.Response(200, json={"data": [
                {"id": self.original.served_model, "status": {"value": "unloaded"}},
                {"id": "test-qwen35", "status": {"value": "loaded"}}]})
        with self.transport(handler):
            await self.controller.replace("qwen35")
            await self.controller.replace("qwen35")
        self.assertNotIn("POST", calls)


class AdmissionTests(unittest.IsolatedAsyncioTestCase):
    async def test_cannot_switch_with_accepted_queries_or_resume_during_loading(self):
        with patch.object(api.controller, "enabled", True), patch.object(api, "inflight", 1), \
             patch.object(api.controller, "replace", new_callable=AsyncMock) as load:
            with self.assertRaises(HTTPException) as busy:
                await api.switch_model(api.ModelChange(model_name=model.name))
            self.assertEqual(busy.exception.status_code, 409)
            load.assert_not_awaited()
        with patch.object(api.controller, "enabled", True), patch.object(api, "switching", True):
            with self.assertRaises(HTTPException):
                await api.resume()

    async def test_switch_blocks_queries_and_other_switches_until_verified(self):
        entered, release = asyncio.Event(), asyncio.Event()
        async def loading(_):
            entered.set()
            await release.wait()
        previous_accepting = api.accepting_requests
        request = QueryRequest(prompt="consulta durante cambio")
        with patch.object(api.controller, "enabled", True), \
             patch.object(api.controller, "replace", side_effect=loading), \
             patch.object(api.runtime, "stop", new_callable=AsyncMock), \
             patch.object(api.runtime, "run", new_callable=AsyncMock) as run:
            task = asyncio.create_task(api.switch_model(api.ModelChange(model_name=model.name)))
            try:
                await entered.wait()
                with self.assertRaises(HTTPException):
                    await api.run_query(request)
                with self.assertRaises(HTTPException):
                    await api.switch_model(api.ModelChange(model_name=model.name))
                run.assert_not_awaited()
                release.set()
                await task
                self.assertFalse(api.accepting_requests)
                self.assertFalse(api.switching)
            finally:
                release.set()
                await task
                api.accepting_requests = previous_accepting


class ProfileTests(unittest.TestCase):
    def test_api_and_router_share_variant_and_options(self):
        root = Path(__file__).resolve().parents[1] / "deploy/models"
        values = read_profiles(root, {"AGENT_QWEN_PROFILE": "qwen.env"})
        preset = router_preset(values)
        self.assertIn("Qwen3-4B-Instruct-2507-Q4_K_M.gguf", preset)
        self.assertIn("Qwen3.5-4B-Q4_K_M.gguf", preset)
        self.assertEqual(json.loads(values["qwen"]["AGENT_INFERENCE_OPTIONS_JSON"]),
                         {})
        explicit = read_profiles(root, {"AGENT_QWEN_PROFILE": "qwen.env", "MODEL_FILE": "ignored.gguf"})
        self.assertEqual(explicit["qwen"]["MODEL_FILE"], "Qwen_Qwen3-4B-Instruct-2507-Q4_K_M.gguf")
        with self.assertRaises(ValueError):
            read_profiles(root, {"AGENT_QWEN_PROFILE": "../other.env"})
