"""Prueba breve de los tres modelos: carga, herramientas forzadas y contrato JSON.

No evalúa exactitud académica ni imprime respuestas. Restaura Qwen al finalizar.
"""
import argparse
import json
import os
import time
from urllib.request import Request, urlopen

from biblioteca_agent.model import models


def call(base, path, key, body=None, timeout=5400):
    request = Request(base + path, headers={"X-API-Key": key, "Authorization": "Bearer " + key,
                                          "Content-Type": "application/json"},
                      data=None if body is None else json.dumps(body).encode())
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--models', nargs='+', choices=['qwen', 'qwen3', 'qwen35'], default=['qwen', 'qwen3', 'qwen35'])
    args = parser.parse_args()
    base = "http://agent-api:8000"
    key = os.environ["AGENT_API_KEY"]
    inference = os.environ["AGENT_INFERENCE_BASE_URL"].removesuffix("/v1")
    inference_key = os.environ["AGENT_INFERENCE_API_KEY"]
    registry = call(base, "/v1/models", key)
    assert {m["name"] for m in registry["modelos"]} == {"qwen", "qwen3", "qwen35"}
    initial = call(base, "/v1/control/status", key)
    assert initial["inflight"] == 0 and not initial["switching"], initial

    def activate(name):
        status = call(base, "/v1/control/status", key)
        if status["model"] != name or not status["loaded"]:
            assert call(base, "/v1/control/drain", key, {})["inflight"] == 0
            call(base, "/v1/control/switch", key, {"model_name": name})
        call(base, "/ready", key)
        call(base, "/v1/control/resume", key, {})

    try:
        for name in args.models:
            start = time.monotonic()
            print(json.dumps({"modelo": name, "fase": "carga"}), flush=True)
            activate(name)
            definition = next(m for m in registry["modelos"] if m["name"] == name)
            if os.environ.get("LLAMA_ARG_MMPROJ_AUTO") == "0":
                props = call(inference, "/props?model=" + definition["served_model"], inference_key)
                assert props["modalities"]["vision"] is False, "Proyector visual innecesario cargado"
            result = call(inference, "/v1/chat/completions", inference_key, {
                "model": definition["served_model"], "temperature": 0, "max_tokens": 96,
                "messages": [{"role": "system", "content": "Usa la función indicada para registrar el idioma solicitado."},
                             {"role": "user", "content": "Solo en español."}],
                "tools": [{"type": "function", "function": {"name": "record_language",
                    "parameters": {"type": "object", "properties": {"idioma": {"type": "string", "enum": ["es", "en", "pt"]}},
                                   "required": ["idioma"], "additionalProperties": False}}}],
                "tool_choice": {"type": "function", "function": {"name": "record_language"}},
                **models[name].request_options,
            }, timeout=300)
            calls = result["choices"][0]["message"].get("tool_calls", [])
            assert len(calls) == 1 and calls[0]["function"]["name"] == "record_language", {
                "modelo": name, "finish_reason": result["choices"][0].get("finish_reason"),
                "tool_calls": len(calls), "usage": result.get("usage"),
            }
            assert json.loads(calls[0]["function"]["arguments"]) == {"idioma": "es"}, name
            statuses = call(inference, "/models", inference_key)["data"]
            assert sum(m["status"]["value"] == "loaded" for m in statuses) == 1
            print(json.dumps({"modelo": name, "resultado": "ok", "herramienta_forzada": True,
                              "json_valido": True, "segundos": round(time.monotonic() - start, 2)}), flush=True)
    finally:
        activate("qwen")
    print(json.dumps({"resultado": "ok", "modelos": len(args.models), "predeterminado": "qwen"}), flush=True)


if __name__ == "__main__":
    main()
