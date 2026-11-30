"""Carga secuencial explícita; nunca se delega la expulsión de pesos al router."""
import asyncio
import json
import os
from pathlib import Path
import time

import httpx

from .config import settings, PROJECT_ROOT
from .model import model, models, router_enabled


class InferenceController:
    def __init__(self):
        self.enabled = router_enabled
        self.loaded = not self.enabled
        self.target = None
        self.error = None
        self.lock = asyncio.Lock()
        self.state_path = Path(os.getenv("AGENT_MODEL_STATE_PATH", str(PROJECT_ROOT / "data/active-model.json")))
        self.timeout = max(30, int(os.getenv("AGENT_MODEL_LOAD_TIMEOUT_SECONDS", "5400")))

    def saved_model(self):
        try:
            name = json.loads(self.state_path.read_text())["model"]
            return name if name in models else model.name
        except (OSError, ValueError, KeyError, TypeError):
            return model.name

    async def statuses(self, client):
        response = await client.get("/models")
        response.raise_for_status()
        return {item["id"]: item["status"] for item in response.json()["data"]}

    async def is_loaded(self):
        if not self.enabled:
            return model.configured()
        try:
            async with self.client() as client:
                status = await self.statuses(client)
            return status.get(model.served_model, {}).get("value") == "loaded"
        except (httpx.HTTPError, ValueError, KeyError):
            return False

    def client(self):
        return httpx.AsyncClient(base_url=settings.inference_base_url.removesuffix("/v1"),
                                 headers={"Authorization": f"Bearer {settings.inference_api_key}"},
                                 timeout=30, trust_env=False)

    async def replace(self, name):
        """El llamador bloquea admisiones y comprueba inflight=0 antes de entrar."""
        definition = models[name]
        async with self.lock:
            self.target, self.error = name, None
            self.loaded = False
            deadline = time.monotonic() + self.timeout
            try:
                async with self.client() as client:
                    statuses = await self.statuses(client)
                    desired = definition.served_model
                    if desired not in statuses:
                        raise RuntimeError("El perfil no existe en el supervisor.")
                    # Esperar la salida del proceso anterior, incluso tras una
                    # respuesta HTTP perdida o un reinicio de la API.
                    for current, status in statuses.items():
                        if status["value"] in {"loaded", "loading", "downloading", "sleeping"} and current != desired:
                            response = await client.post("/models/unload", json={"model": current})
                            response.raise_for_status()
                    while True:
                        statuses = await self.statuses(client)
                        if all(s["value"] not in {"loaded", "loading", "downloading", "sleeping"}
                               for key, s in statuses.items() if key != desired):
                            break
                        if time.monotonic() > deadline:
                            raise TimeoutError("No terminó la descarga de memoria del modelo anterior.")
                        await asyncio.sleep(0.5)
                    status = statuses[desired]
                    if status["value"] not in {"loaded", "loading", "downloading", "sleeping"}:
                        response = await client.post("/models/load", json={"model": desired})
                        response.raise_for_status()
                    while True:
                        statuses = await self.statuses(client)
                        status = statuses[desired]
                        if status["value"] == "loaded":
                            break
                        if status.get("failed") or time.monotonic() > deadline:
                            raise RuntimeError("No se pudo cargar el modelo seleccionado.")
                        await asyncio.sleep(1)
                self.state_path.parent.mkdir(parents=True, exist_ok=True)
                temporary = self.state_path.with_suffix(".tmp")
                temporary.write_text(json.dumps({"model": name}))
                temporary.replace(self.state_path)
                model.select(definition)
                self.loaded = True
            except Exception:
                self.error = "No se pudo sustituir el modelo. Puede reintentar o restaurar el anterior."
                raise
            finally:
                self.target = None


controller = InferenceController()
