"""Configuración inmutable del servicio obtenida desde variables de entorno."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RESOURCES_DIR = PROJECT_ROOT / "resources"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"


def _boolean(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.casefold() in {"1", "true", "yes"}


def _csv(name: str) -> tuple[str, ...]:
    return tuple(value.strip() for value in os.getenv(name, "").split(",") if value.strip())


def _classification_mode():
    value = os.getenv('AGENT_CLASSIFICATION_MODE', 'stable').strip()
    if value not in {'stable', 'facets'}:
        raise RuntimeError('AGENT_CLASSIFICATION_MODE debe ser stable o facets')
    return value


def _json_object(name: str) -> dict[str, Any]:
    raw = os.getenv(name, "{}").strip() or "{}"
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{name} debe contener un objeto JSON válido.") from exc
    if not isinstance(value, dict):
        raise RuntimeError(f"{name} debe contener un objeto JSON.")
    return value


@dataclass(frozen=True, slots=True)
class Settings:
    classification_mode: str
    api_key: str
    model_name: str
    model_aliases: tuple[str, ...]
    model_checkpoint: str
    served_model: str
    inference_base_url: str
    inference_api_key: str
    inference_request_options: dict[str, Any]
    max_concurrency: int
    concurrency_wait_seconds: float
    script_timeout_seconds: int
    inference_max_tokens: int
    inference_request_timeout_seconds: int
    auto_index_rag: bool
    rag_path: Path

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            classification_mode=_classification_mode(),
            api_key=os.getenv("AGENT_API_KEY", ""),
            model_name=os.getenv("AGENT_MODEL_NAME", "qwen").strip(),
            model_aliases=_csv("AGENT_MODEL_ALIASES"),
            model_checkpoint=os.getenv("MODEL_CHECKPOINT", "bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF").strip(),
            served_model=os.getenv("AGENT_SERVED_MODEL", "biblioteca-qwen3-4b-instruct-2507").strip(),
            inference_base_url=os.getenv("AGENT_INFERENCE_BASE_URL", "").strip().rstrip("/"),
            inference_api_key=os.getenv("AGENT_INFERENCE_API_KEY", "").strip(),
            inference_request_options=_json_object("AGENT_INFERENCE_OPTIONS_JSON"),
            max_concurrency=max(1, int(os.getenv("AGENT_MAX_CONCURRENCY", "8"))),
            concurrency_wait_seconds=max(
                0.05, float(os.getenv("AGENT_CONCURRENCY_WAIT_SECONDS", "1.0"))
            ),
            script_timeout_seconds=max(1, int(os.getenv("SCRIPT_TIMEOUT_SECONDS", "20"))),
            inference_max_tokens=max(128, int(os.getenv("AGENT_MAX_TOKENS", "384"))),
            inference_request_timeout_seconds=max(
                30, int(os.getenv("AGENT_INFERENCE_TIMEOUT_SECONDS", "1800"))
            ),
            auto_index_rag=_boolean("AUTO_INDEX_RAG", True),
            rag_path=Path(
                os.getenv("RAG_DB_PATH", str(PROJECT_ROOT / "data" / "rag.sqlite3"))
            ),
        )


settings = Settings.from_env()
