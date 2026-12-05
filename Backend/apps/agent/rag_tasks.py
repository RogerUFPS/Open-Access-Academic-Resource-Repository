"""Indexación recuperable, separada de aprobación e inferencia generativa."""
import logging

from celery import shared_task
from django.conf import settings

from .rag_retrieval import index_revision, pending_revisions

logger = logging.getLogger(__name__)


@shared_task(name="apps.agent.index_rag_revision", queue="harvesting", priority=5)
def index_rag_revision(revision_id):
    if not settings.RAG_ENABLED:
        return
    try:
        index_revision(revision_id)
    except Exception as exc:
        logger.warning("Embedding RAG pendiente (%s).", type(exc).__name__)


@shared_task(name="apps.agent.reconcile_rag", queue="harvesting", priority=5)
def reconcile_rag(after_id=0):
    if not settings.RAG_ENABLED:
        return
    batch = list(pending_revisions(after_id=after_id))
    for revision_id in batch:
        index_rag_revision(revision_id)
    if len(batch) == 32:
        # Avanzar aunque algunos textos fallen: los primeros 32 no pueden
        # impedir para siempre la preparación de ejemplos posteriores.
        try:
            reconcile_rag.apply_async(kwargs={"after_id": batch[-1]}, retry=False)
        except Exception as exc:
            logger.warning("Barrido RAG pendiente de continuar (%s).", type(exc).__name__)


def schedule_index(revision_id):
    if settings.RAG_ENABLED:
        try:
            index_rag_revision.apply_async(args=[revision_id], retry=False)
        except Exception as exc:
            # Aprobar no depende del broker. Beat repara la publicación perdida.
            logger.warning("Indexación RAG pendiente de publicar (%s).", type(exc).__name__)
