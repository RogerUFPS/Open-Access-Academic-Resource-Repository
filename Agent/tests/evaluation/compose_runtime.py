"""Acceso al despliegue del Compose raíz sin fijar nombres de contenedores."""
import json
from pathlib import Path
import subprocess

PROJECT = Path(__file__).resolve().parents[3]


def compose_command():
    return ["docker", "compose", "--env-file", str(PROJECT / "Agent/.env"),
            "-f", str(PROJECT / "docker-compose.yml")]


def container_id(compose, service, environment=None):
    value = subprocess.check_output([*compose, "ps", "-q", service],
                                    env=environment, text=True).strip()
    if not value or len(value.splitlines()) != 1:
        raise RuntimeError(f"Se esperaba un contenedor activo para {service}.")
    return value


def inference_network(api, llama):
    containers = json.loads(subprocess.check_output(["docker", "inspect", api, llama], text=True))
    shared = set(containers[0]["NetworkSettings"]["Networks"]) & set(containers[1]["NetworkSettings"]["Networks"])
    if len(shared) != 1:
        raise RuntimeError("La API y llama.cpp deben compartir una red de inferencia.")
    return shared.pop()
