from unittest.mock import patch

import httpx
from django.test import SimpleTestCase, override_settings

from apps.agent.client import AgentClient, AgentUnavailable


@override_settings(AGENT_URL="http://agent:8000", AGENT_TIMEOUT_SECONDS=60, AGENT_SERVICE_API_KEY="agent-test")
class AgentClientTests(SimpleTestCase):
    def test_all_models_use_the_same_service(self):
        for name in ("qwen", "qwen3", "qwen35"):
            with AgentClient(name) as client:
                self.assertEqual(str(client.http.base_url), "http://agent:8000")
                self.assertNotIn("Modal-Key", client.http.headers)

    @override_settings(AGENT_SERVICE_API_KEY="")
    def test_missing_service_key_fails_before_connecting(self):
        with patch("apps.agent.client.httpx.Client") as http:
            with self.assertRaisesMessage(AgentUnavailable, "AGENT_SERVICE_API_KEY"):
                AgentClient("qwen")
        http.assert_not_called()

    def test_query_includes_examples_from_all_stages(self):
        examples = [{"stage": stage} for stage in ("clarification", "recommendation", "abstention")]
        with AgentClient("qwen") as client, patch.object(client, "call") as call, \
                patch.object(client, "sync_catalog", return_value="digest"), \
                patch("apps.agent.rag_retrieval.retrieve_examples", return_value=examples) as retrieve:
            client.query("Consulta", {}, '"digest"')
        retrieve.assert_called_once_with("Consulta", stage=None)
        self.assertEqual(call.call_args.kwargs["json"]["rag_examples"], examples)

    def test_activate_replaces_then_verifies_before_resuming(self):
        with AgentClient("qwen35") as client, patch.object(client, "call") as call:
            call.side_effect = [{"model": "qwen35"}, {"modelo_predeterminado": "qwen35", "loaded": True},
                                {"status": "ready"}, {"accepting_requests": True}]
            client.activate()
            self.assertEqual([(c.args[0], c.args[1]) for c in call.call_args_list],
                             [("POST", "/v1/control/switch"), ("GET", "/v1/models"),
                              ("GET", "/ready"), ("POST", "/v1/control/resume")])
            self.assertEqual(call.call_args_list[0].kwargs["json"], {"model_name": "qwen35"})

    def test_cold_start_retries_only_safe_preparation(self):
        calls = []
        def handler(request):
            calls.append(request)
            return httpx.Response(503 if len(calls) == 1 else 200, json={"available": True})
        with AgentClient("qwen") as client:
            client.http.close()
            client.http = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://qwen")
            with patch("apps.agent.client.time.sleep") as sleep:
                self.assertTrue(client.call("GET", "/v1/catalog/snapshots/example")["available"])
                sleep.assert_called_once_with(2)
        self.assertEqual(len(calls), 2)

    def test_unknown_query_outcome_never_repeats_inference(self):
        calls = []
        def handler(request):
            calls.append(request)
            raise httpx.ReadError("Respuesta perdida", request=request)
        with AgentClient("qwen") as client:
            client.http.close()
            client.http = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://qwen")
            with patch("apps.agent.client.time.sleep") as sleep:
                with self.assertRaises(AgentUnavailable):
                    client.call("POST", "/v1/query", json={"prompt": "IA"})
                sleep.assert_not_called()
        self.assertEqual(len(calls), 1)
