"""Retirar únicamente los índices reconstruibles de la recuperación anterior."""
import logging
from pathlib import Path

from .config import PROJECT_ROOT


def remove_legacy_rag_indexes(paths=None):
    paths = paths if paths is not None else [PROJECT_ROOT / "data/rag.sqlite3", Path("/tmp/biblioteca/rag.sqlite3")]
    for path in paths:
        for suffix in ("", "-wal", "-shm"):
            try:
                Path(str(path)+suffix).unlink(missing_ok=True)
            except OSError:
                logging.getLogger(__name__).warning("No se pudo retirar un índice RAG obsoleto.")
