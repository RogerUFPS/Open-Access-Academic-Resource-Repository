"""Perfiles disponibles y referencia compartida al único modelo activo."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from typing import Any

from .config import settings, PROJECT_ROOT
from .profiles import read_profiles


class ModelConfigurationError(RuntimeError):
    """La réplica no tiene un endpoint llama.cpp utilizable."""


@dataclass(frozen=True, slots=True)
class ModelDefinition:
    name: str
    aliases: tuple[str, ...]
    served_model: str
    checkpoint: str
    base_url: str
    api_key: str
    request_options: dict[str, Any]

    @property
    def public_names(self) -> tuple[str, ...]:
        return (self.name, *self.aliases)

    def accepts(self, name: str) -> bool:
        return name in self.public_names

    def configured(self) -> bool:
        return bool(self.base_url and self.api_key and self.served_model)

    def endpoint(self) -> tuple[str, str]:
        if not self.configured():
            raise ModelConfigurationError(
                "Falta configurar AGENT_INFERENCE_BASE_URL, AGENT_INFERENCE_API_KEY o "
                "AGENT_SERVED_MODEL para esta réplica."
            )
        return self.base_url, self.api_key

    def status(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "aliases": list(self.aliases),
            "served_model": self.served_model,
            "checkpoint": self.checkpoint,
            "configured": self.configured(),
        }


model = ModelDefinition(
    name=settings.model_name,
    aliases=settings.model_aliases,
    served_model=settings.served_model,
    checkpoint=settings.model_checkpoint,
    base_url=settings.inference_base_url,
    api_key=settings.inference_api_key,
    request_options=settings.inference_request_options,
)


class ActiveModel:
    """Referencia estable: todos los módulos observan la misma selección."""
    def __init__(self, definition):
        self.definition = definition

    def __getattr__(self, name):
        return getattr(self.definition, name)

    def select(self, definition):
        self.definition = definition


model = ActiveModel(model)
router_enabled = os.getenv("AGENT_MODEL_ROUTER", "false").lower() in {"1", "true", "yes"}
models = {model.name: model.definition}
if router_enabled:
    models = {
        name: ModelDefinition(name, tuple(p["AGENT_MODEL_ALIASES"].split(",")),
                              p["AGENT_SERVED_MODEL"], p["MODEL_CHECKPOINT"],
                              settings.inference_base_url, settings.inference_api_key,
                              json.loads(p.get("AGENT_INFERENCE_OPTIONS_JSON", "{}")))
        for name, p in read_profiles(PROJECT_ROOT / "deploy/models", os.environ).items()
    }
    model.select(models[settings.model_name])
