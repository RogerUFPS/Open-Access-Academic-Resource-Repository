"""Una única instancia E5 para indexación y consultas de todos los trabajadores."""
import asyncio
import logging
import os
import secrets
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

MODEL = "intfloat/multilingual-e5-small"
REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
MODEL_ID = f"{MODEL}@{REVISION}:passage-message-context-v1"
lock = threading.Lock()
encoder = None
gate = asyncio.Semaphore(1)


def get_encoder():
    global encoder
    if encoder is None:
        import torch
        from huggingface_hub import snapshot_download
        from huggingface_hub.errors import LocalEntryNotFoundError
        from sentence_transformers import SentenceTransformer
        torch.set_num_threads(max(1, int(os.getenv("RAG_ENCODER_THREADS", "2"))))
        files = ["config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json",
                 "sentencepiece.bpe.model", "special_tokens_map.json", "sentence_bert_config.json",
                 "modules.json", "1_Pooling/config.json"]
        try:
            snapshot = snapshot_download(MODEL, revision=REVISION, local_files_only=True)
            if any(not (Path(snapshot)/name).is_file() for name in files):
                raise FileNotFoundError("Snapshot incompleto.")
        except (LocalEntryNotFoundError, FileNotFoundError):
            snapshot = snapshot_download(MODEL, revision=REVISION, allow_patterns=files)
        # Cargar una ruta local evita consultas de metadatos de AutoTokenizer
        # incluso cuando los pesos están en caché y el servidor no tiene red.
        candidate = SentenceTransformer(snapshot, device="cpu", trust_remote_code=False, local_files_only=True)
        candidate.max_seq_length = 512
        encoder = candidate
    return encoder


def encode(texts, kind):
    with lock:
        model = get_encoder()
        inputs = [f"{kind}: {text}" for text in texts]
        # No indexar una representación que haya perdido silenciosamente parte
        # de la consulta/contexto. El Backend continuará sin estos ejemplos.
        if any(len(ids) > 512 for ids in model.tokenizer(inputs, truncation=False)["input_ids"]):
            raise ValueError("El texto excede los 512 tokens admitidos por E5.")
        return model.encode(inputs, normalize_embeddings=True, batch_size=8, show_progress_bar=False).tolist()


async def warmup():
    while True:
        try:
            await asyncio.to_thread(encode, ["preparación"], "query")
            return
        except Exception as exc:
            logging.getLogger(__name__).warning("E5 no preparado (%s).", type(exc).__name__)
            await asyncio.sleep(30)


@asynccontextmanager
async def lifespan(_app):
    task = asyncio.create_task(warmup())
    yield
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


app = FastAPI(title="Codificador privado del agente", lifespan=lifespan)


def authenticate(x_api_key: str | None = Header(default=None)):
    key = os.getenv("AGENT_API_KEY", "")
    if not key.strip():
        raise HTTPException(503, "AGENT_API_KEY no está configurada.")
    if not x_api_key or not secrets.compare_digest(key.encode(), x_api_key.encode()):
        raise HTTPException(401, "Clave inválida.")


class EncodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["query", "passage"]
    texts: list[str] = Field(min_length=1, max_length=16)


@app.get("/health")
def health():
    return {"status": "healthy", "ready": encoder is not None, "model_id": MODEL_ID}


@app.post("/v1/encode", dependencies=[Depends(authenticate)])
async def embeddings(request: EncodeRequest):
    if any(not text.strip() or len(text) > 20000 for text in request.texts):
        raise HTTPException(422, "Se requieren textos no vacíos de hasta 20000 caracteres.")
    if encoder is None:
        raise HTTPException(503, "El codificador se está preparando.")
    # Evitar acumular trabajo cuando llegan solicitudes mientras se indexa.
    try:
        await asyncio.wait_for(gate.acquire(), timeout=0.05)
    except TimeoutError as exc:
        raise HTTPException(429, "El codificador está ocupado.") from exc
    try:
        try:
            vectors = await asyncio.to_thread(encode, request.texts, request.kind)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    finally:
        gate.release()
    return {"model": MODEL, "revision": REVISION, "model_id": MODEL_ID, "dimensions": 384, "vectors": vectors}
