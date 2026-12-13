"""Cliente privado. Nunca reenvía cookies, IP ni credenciales del visitante."""
import json
import time
from urllib.parse import urlparse

import httpx
from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder

from .model_choices import MODEL_NAMES


class AgentUnavailable(Exception):
    pass


def configured_models():
    parsed = urlparse(settings.AGENT_URL)
    available = bool(parsed.scheme in {"http", "https"} and parsed.hostname)
    return dict.fromkeys(MODEL_NAMES, available)


class AgentClient:
    def __init__(self, name, timeout=None):
        url = settings.AGENT_URL.rstrip("/")
        if not configured_models().get(name):
            raise AgentUnavailable("El modelo no tiene un endpoint configurado.")
        if not settings.AGENT_SERVICE_API_KEY.strip():
            raise AgentUnavailable("AGENT_SERVICE_API_KEY no está configurada.")
        headers = {"Connection": "close", "X-API-Key": settings.AGENT_SERVICE_API_KEY}
        self.name = name
        timeout = settings.AGENT_TIMEOUT_SECONDS if timeout is None else timeout
        self.deadline = time.monotonic() + timeout
        self.http = httpx.Client(base_url=url, headers=headers, follow_redirects=False,
            timeout=httpx.Timeout(timeout, connect=min(15, timeout)), trust_env=False)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.http.close()

    def call(self, method, path, **kwargs):
        # Solo repetir operaciones idempotentes, nunca POST /v1/query: una
        # desconexión allí no permite saber si ya se ejecutó la inferencia.
        retry_safe = kwargs.pop("retry", True) and (method == "GET" or path == "/v1/catalog/snapshots")
        delay = 2
        while True:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise AgentUnavailable("Se agotó el tiempo de espera del agente.")
            try:
                response = self.http.request(method, path,
                    timeout=httpx.Timeout(remaining, connect=min(15, remaining)), **kwargs)
                response.raise_for_status()
                return response.json()
            except (httpx.HTTPError, ValueError) as exc:
                transient = isinstance(exc, httpx.TransportError) or (
                    isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in {408, 425, 429, 502, 503, 504})
                if retry_safe and transient and self.deadline - time.monotonic() > delay:
                    time.sleep(delay)
                    delay = min(delay * 2, 10)
                    continue
                # No registrar URL, headers, cuerpo ni credenciales.
                raise AgentUnavailable("El servicio del modelo no está disponible o devolvió datos inválidos.") from exc

    def sync_catalog(self, snapshot, etag):
        digest = etag.strip('"')
        status = self.call("GET", f"/v1/catalog/snapshots/{digest}")
        if not status.get("available"):
            payload = json.loads(json.dumps(snapshot, cls=DjangoJSONEncoder))
            self.call("POST", "/v1/catalog/snapshots", json={"digest": digest, "snapshot": payload})
        return digest

    def query(self, prompt, snapshot, etag, previous_prompt="", previous_topic="", previous_state=None):
        digest = self.sync_catalog(snapshot, etag)
        from .rag_retrieval import retrieve_examples
        examples = retrieve_examples(prompt, stage=None)
        return self.call("POST", "/v1/query", json={"prompt": prompt, "model_name": self.name,
            "rag_examples": examples,
            "catalog_digest": digest, "previous_prompt": previous_prompt,
            "previous_topic": previous_topic, "return_analysis": True,
            **({'previous_state': previous_state} if previous_state else {})})

    def control(self, action="status"):
        return self.call("GET" if action == "status" else "POST", f"/v1/control/{action}")

    def verify(self):
        status = self.call("GET", "/v1/models")
        if status.get("modelo_predeterminado") != self.name or not status.get("loaded"):
            raise AgentUnavailable("El endpoint sirve un modelo distinto al solicitado.")
        self.call("GET", "/ready", retry=False)

    def activate(self):
        # Idempotente en el agente. Si se pierde la respuesta, el reconciliador
        # verifica/reintenta; nunca repite una consulta del usuario.
        self.call("POST", "/v1/control/switch", json={"model_name": self.name})
        self.verify()
        self.control("resume")
