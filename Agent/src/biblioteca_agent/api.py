"""Aplicación HTTP del agente."""

from __future__ import annotations

import asyncio
import os
import secrets
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException

from . import __version__
from .catalog import clear_backend_snapshot_cache, load_snapshot
from .config import settings
from .contracts import QueryRequest
from .model import ModelConfigurationError, model
from .model import models
from .inference import controller
from .runtime import AgentRuntime
from .request_context import catalog_path, analysis
from . import snapshots
from pydantic import BaseModel, Field


runtime = AgentRuntime()
gate_lock = asyncio.Lock()
accepting_requests = not controller.enabled
inflight = 0
switching = False


class ModelChange(BaseModel):
    model_config = {"extra": "forbid"}
    model_name: str = Field(min_length=1, max_length=120)


class CatalogUpload(BaseModel):
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    snapshot: dict[str, Any]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await runtime.start()
    async def restore():
        while True:
            try:
                await switch_model(ModelChange(model_name=controller.saved_model()))
                await resume()
                return
            except HTTPException:
                await asyncio.sleep(15)
    initialization = asyncio.create_task(restore()) if controller.enabled else None
    try:
        yield
    finally:
        if initialization:
            initialization.cancel()
            await asyncio.gather(initialization, return_exceptions=True)
        await runtime.stop()


app = FastAPI(
    title="Agente orientador de literatura",
    version=__version__,
    lifespan=lifespan,
)


def authenticate(x_api_key: str | None = Header(default=None)) -> None:
    if not settings.api_key.strip():
        raise HTTPException(status_code=503, detail="AGENT_API_KEY no está configurada.")
    if not x_api_key or not secrets.compare_digest(x_api_key.encode(), settings.api_key.encode()):
        raise HTTPException(status_code=401, detail="API key inválida.")


@app.get("/health")
async def health():
    """Liveness mínima; no depende de modelos ni almacenamiento."""
    return {"status": "healthy"}


@app.get("/health/details")
async def health_details():
    return {
        "status": "ok",
        "provider": "llama.cpp",
        "model": model.name,
        "max_concurrency": settings.max_concurrency,
        "active_requests": runtime.active_requests,
        "rag_source": "backend_pgvector",
    }


@app.get("/ping")
async def ping():
    return {"status": "healthy"}


@app.get("/ready")
async def ready():
    model_status = model.status()
    if not model_status["configured"] or switching or not controller.loaded or not await controller.is_loaded():
        raise HTTPException(
            status_code=503,
            detail={
                "message": "La réplica no tiene un endpoint llama.cpp configurado.",
                "model": model.name,
            },
        )
    return {"status": "ready", "model": model_status}


def _catalog_summary(snapshot: dict[str, Any]) -> dict[str, Any]:
    configured_file = os.getenv("AGENT_CATALOG_SNAPSHOT", "").strip()
    backend_url = os.getenv("AGENT_BACKEND_SNAPSHOT_URL", "").strip()
    source = "archivo_configurado" if configured_file else "backend_publico" if backend_url else "no_configurado"
    return {
        "schema_version": snapshot["schema_version"],
        "fuente": source,
        "conteos": {
            key: len(snapshot[key])
            for key in ("programas", "areas", "filtros", "plataformas", "revistas")
        },
        "programas": [{"id": item["id"], "nombre": item["nombre"]} for item in snapshot["programas"]],
        "areas": [{"id": item["id"], "nombre": item["nombre"]} for item in snapshot["areas"]],
        "plataformas": [
            {"id": item["id"], "nombre": item["nombre"]} for item in snapshot["plataformas"]
        ],
    }


async def _read_catalog_summary() -> dict[str, Any]:
    try:
        snapshot = await asyncio.to_thread(load_snapshot)
    except (OSError, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail=f"No fue posible leer el catálogo ({type(exc).__name__}).",
        ) from exc
    return _catalog_summary(snapshot)


@app.get("/v1/catalog/summary", dependencies=[Depends(authenticate)])
async def catalog_summary():
    return await _read_catalog_summary()


@app.post("/v1/catalog/refresh", dependencies=[Depends(authenticate)])
async def refresh_catalog():
    await asyncio.to_thread(clear_backend_snapshot_cache)
    return await _read_catalog_summary()


@app.post("/v1/query", dependencies=[Depends(authenticate)])
async def run_query(request: QueryRequest):
    global inflight
    async with gate_lock:
        if not accepting_requests:
            raise HTTPException(status_code=503, detail="La réplica está drenando peticiones.", headers={"Retry-After": "10"})
        if not model.accepts(request.model_name):
            raise HTTPException(status_code=409, detail="El modelo activo ha cambiado.")
        inflight += 1
    acquired = False
    path_token = analysis_token = None
    try:
        if request.catalog_digest:
            path = snapshots.path_for(request.catalog_digest)
            if not path.is_file():
                raise HTTPException(status_code=409, detail="Catálogo no sincronizado.")
            path_token = catalog_path.set(path)
        analysis_token = analysis.set({})
        try:
            await asyncio.wait_for(runtime.request_slots.acquire(), timeout=settings.concurrency_wait_seconds)
            acquired = True
        except TimeoutError as exc:
            raise HTTPException(status_code=429, detail="La réplica está ocupada.", headers={"Retry-After": "1"}) from exc
        runtime.active_requests += 1
        try:
            response = await runtime.run(request)
            if request.return_analysis:
                return {"respuesta": response, "analisis": analysis.get(), "modelo": model.name,
                    "catalog_digest": request.catalog_digest}
            return response
        except ModelConfigurationError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    finally:
        if acquired:
            runtime.active_requests -= 1
            runtime.request_slots.release()
        if path_token is not None:
            catalog_path.reset(path_token)
        if analysis_token is not None:
            analysis.reset(analysis_token)
        async with gate_lock:
            inflight -= 1


@app.get("/v1/catalog/snapshots/{digest}", dependencies=[Depends(authenticate)])
async def snapshot_status(digest: str):
    import re
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise HTTPException(status_code=422, detail="Hash inválido.")
    return {"available": snapshots.path_for(digest).is_file()}


@app.post("/v1/catalog/snapshots", dependencies=[Depends(authenticate)])
async def upload_snapshot(upload: CatalogUpload):
    try:
        await asyncio.to_thread(snapshots.install, upload.digest, upload.snapshot)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"available": True, "digest": upload.digest}


@app.get("/v1/control/status", dependencies=[Depends(authenticate)])
async def control_status():
    async with gate_lock:
        return {"model": model.name, "accepting_requests": accepting_requests, "inflight": inflight,
                "switching": switching, "target_model": controller.target,
                "loaded": controller.loaded, "error": controller.error}


@app.post("/v1/control/switch", dependencies=[Depends(authenticate)])
async def switch_model(change: ModelChange):
    global accepting_requests, switching
    if not controller.enabled:
        raise HTTPException(status_code=409, detail="El supervisor de modelos no está habilitado.")
    if change.model_name not in models:
        raise HTTPException(status_code=422, detail="Modelo no configurado.")
    async with gate_lock:
        if inflight or switching:
            raise HTTPException(status_code=409, detail="Hay consultas o un cambio en curso.")
        accepting_requests, switching = False, True
    try:
        await controller.replace(change.model_name)
        await runtime.stop()
        runtime.verdict_cache.clear()
        # Reanudar es una operación explícita del Backend después de verificar.
        return {"model": model.name, "loaded": True, "accepting_requests": False}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=controller.error or "No fue posible cargar el modelo.") from exc
    finally:
        async with gate_lock:
            switching = False


@app.post("/v1/control/drain", dependencies=[Depends(authenticate)])
async def drain():
    global accepting_requests
    async with gate_lock:
        accepting_requests = False
        return {"model": model.name, "accepting_requests": False, "inflight": inflight}


@app.post("/v1/control/resume", dependencies=[Depends(authenticate)])
async def resume():
    global accepting_requests
    if controller.enabled and (switching or not controller.loaded or not await controller.is_loaded()):
        raise HTTPException(status_code=503, detail="El modelo todavía no está listo.")
    async with gate_lock:
        if switching:
            raise HTTPException(status_code=409, detail="Cambio en curso.")
        accepting_requests = True
        return {"model": model.name, "accepting_requests": True, "inflight": inflight}


@app.get("/v1/models", dependencies=[Depends(authenticate)])
async def list_models():
    return {
        "provider": "llama.cpp",
        "modelo_predeterminado": model.name,
        "loaded": controller.loaded and not switching,
        "modelos": [definition.status() for definition in models.values()],
    }
