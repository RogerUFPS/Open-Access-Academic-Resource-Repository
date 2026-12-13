import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from biblioteca_embeddings import api


class EmbeddingServiceTests(unittest.TestCase):
    def test_private_key_is_required(self):
        client = TestClient(api.app)
        payload = {"kind": "query", "texts": ["Texto"]}
        with patch.dict(os.environ, {"AGENT_API_KEY": ""}), patch.object(api, "encoder", object()), patch.object(api, "encode") as encode:
            self.assertEqual(client.get("/health").status_code, 200)
            self.assertEqual(client.post("/v1/encode", json=payload).status_code, 503)
            encode.assert_not_called()
        with patch.dict(os.environ, {"AGENT_API_KEY": "fixture-secret"}):
            self.assertEqual(client.post("/v1/encode", json=payload).status_code, 401)
            response = client.post("/v1/encode", json=payload, headers={"X-API-Key": "incorrecta"})
            self.assertEqual(response.status_code, 401)

    def test_unready_service_does_not_load_a_copy_in_request_worker(self):
        with patch.dict(os.environ, {"AGENT_API_KEY": "fixture-secret"}), patch.object(api, "encoder", None), patch.object(api, "get_encoder") as load:
            client = TestClient(api.app, headers={"X-API-Key": "fixture-secret"})
            response = client.post("/v1/encode", json={"kind": "query", "texts": ["Texto"]})
            self.assertEqual(response.status_code, 503)
            load.assert_not_called()

    def test_request_uses_prefix_kind_and_fixed_model_profile(self):
        with patch.dict(os.environ, {"AGENT_API_KEY": "fixture-secret"}), patch.object(api, "encoder", object()), patch.object(api, "encode", return_value=[[1.0]+[0.0]*383]) as encode:
            client = TestClient(api.app, headers={"X-API-Key": "fixture-secret"})
            response = client.post("/v1/encode", json={"kind": "passage", "texts": ["Mensaje en español"]})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["model_id"], api.MODEL_ID)
            encode.assert_called_once_with(["Mensaje en español"], "passage")

    def test_rejects_empty_oversized_and_unbounded_batches(self):
        client = TestClient(api.app, headers={"X-API-Key": "fixture-secret"})
        with patch.dict(os.environ, {"AGENT_API_KEY": "fixture-secret"}):
            for texts in ([""], ["x"*20001], ["Texto"]*17):
                self.assertEqual(client.post("/v1/encode", json={"kind": "query", "texts": texts}).status_code, 422)

    def test_encoder_rejects_token_overflow_instead_of_truncating(self):
        from types import SimpleNamespace
        model = SimpleNamespace(tokenizer=lambda *args, **kwargs: {"input_ids": [[1]*513]})
        with patch.object(api, "encoder", model), self.assertRaises(ValueError):
            api.encode(["Texto"], "query")
