"""Prueba CPU real con el cliente Backend y un único endpoint privado.

python /validation/smoke_model_switch.py /catalog.json --target qwen35
No escribe conversaciones ni cambia la base de datos de Django.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path.cwd()))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--source", default="qwen")
    parser.add_argument("--target", default="qwen35")
    args = parser.parse_args()
    import django
    django.setup()
    from django.conf import settings
    from apps.agent.client import AgentClient
    from apps.agent.tasks import validate_result
    settings.AGENT_SERVICE_API_KEY = os.environ["AGENT_API_KEY"]
    settings.AGENT_TIMEOUT_SECONDS = 7200
    snapshot = json.loads(args.snapshot.read_text())
    raw = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    etag = '"' + hashlib.sha256(raw).hexdigest() + '"'

    def emit(event, **data):
        print(json.dumps({"evento": event, **data}, ensure_ascii=False), flush=True)

    def query(name):
        start = time.monotonic()
        with AgentClient(name) as client:
            client.verify()
            payload = client.query("Dame una receta de pizza casera", snapshot, etag)
        response, analysis = validate_result(payload, name, snapshot)
        emit("consulta", modelo=name, segundos=round(time.monotonic() - start, 3),
             respuesta=response, inferencias=analysis.get("inferencias", []), contrato_valido=True)
        assert response["estado"] == "fuera_de_tema", response["estado"]
        assert any(item.get("completada") for item in analysis.get("inferencias", [])), "Falta inferencia real"

    def activate(name):
        start = time.monotonic()
        emit("cambio_inicio", modelo=name)
        with AgentClient(name) as client:
            assert client.control("drain")["inflight"] == 0
            client.activate()
            assert client.control()["model"] == name
        emit("cambio_fin", modelo=name, segundos=round(time.monotonic() - start, 3))
    query(args.source)
    try:
        activate(args.target)
        query(args.target)
    finally:
        activate(args.source)
    emit("resultado", estado="ok", servicio_unico=True)


if __name__ == "__main__":
    main()
