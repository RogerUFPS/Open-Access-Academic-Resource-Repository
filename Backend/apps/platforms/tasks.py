"""Tasks del monitor de enlaces sobre la cola compartida `harvesting` (con prioridad)."""

import logging

from celery import shared_task
from django.db import transaction
from django.db.utils import (
    InterfaceError,
    OperationalError as DatabaseOperationalError,
    ProgrammingError,
)
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.account.email import EmailDeliveryError

from . import link_queue, models, services
from .notifications import notify_confirmed_failures

logger = logging.getLogger(__name__)
TASK_RETRIES = 5


@shared_task(
    bind=True, autoretry_for=(Exception,), retry_backoff=True,
    retry_jitter=True, max_retries=TASK_RETRIES,
    name="apps.platforms.dispatch_link_checks",
)
def dispatch_link_checks(self, run_id):
    """Planifica la ronda: anota sus enlaces en la cola con su prioridad.

    Solo usa la base y RabbitMQ; nunca hace HTTP. Repetirla es seguro: la cola
    deduplica por enlace y solo sube prioridades.
    """
    with transaction.atomic():
        run = models.LinkCheckRun.objects.select_for_update().get(pk=run_id)
        if run.finished_at is not None:
            return
        logger.info(
            "Planificando ronda de enlaces: run=%s mode=%s priority=%s",
            run.pk, run.mode, run.priority,
        )
        result = link_queue.enqueue(run, link_queue.run_contexts(run).iterator())
        run.planned = True
        run.save(update_fields=["planned"])
        logger.info(
            "Ronda de enlaces planificada: run=%s mensajes=%s", run.pk, result.published,
        )
    # Las rondas que cedieron su último enlace a esta se cierran aquí.
    for displaced_run_id in sorted(result.displaced_run_ids | {run_id}):
        complete_link_run(displaced_run_id)


def complete_link_run(run_id):
    """Cierra la ronda cuando no le quedan enlaces y pide UN resumen de caídas."""
    with transaction.atomic():
        run = models.LinkCheckRun.objects.select_for_update().get(pk=run_id)
        if not run.planned or link_queue.pending_count(run.pk):
            return
        if run.finished_at is None:
            run.finished_at = timezone.now()
            run.save(update_fields=["finished_at"])
        # El envío es idempotente frente a workers simultáneos y consulta el
        # estado persistente vigente (failure_notified_at deduplica). Un fallo
        # del broker aquí solo se registra: la verificación ya quedó guardada y
        # la próxima ronda que termine volverá a pedir el resumen.
        transaction.on_commit(notify_link_failures.delay, robust=True)


@shared_task(
    bind=True, autoretry_for=(Exception,), retry_backoff=True,
    retry_jitter=True, max_retries=TASK_RETRIES,
    name="apps.platforms.check_queued_link",
)
def check_queued_link(self, item_id, priority):
    """Verifica un enlace de la cola, si el mensaje sigue vigente.

    Descarta el mensaje si el enlace ya se verificó o si su prioridad no
    coincide con la de la fila (es un mensaje anterior a una subida de
    prioridad). La verificación es la lógica central de siempre.
    """
    item = link_queue.claim(item_id, priority)
    if item is None:
        return
    try:
        services.check_link_context(
            platform=item.platform,
            journal_platform=item.journal_platform,
            user=item.run.requested_by,
            check_run_id=item.run_id,
        )
    except (ValidationError, models.Platform.DoesNotExist):
        # El contexto dejó de ser verificable (URL retirada, relación archivada).
        logger.info("Contexto de enlace ya no elegible: item=%s", item_id)
    except Exception:
        link_queue.release(item)
        logger.exception("Error comprobando enlace en cola: item=%s", item_id)
        raise
    run_id = link_queue.finish(item)
    if run_id is not None:
        complete_link_run(run_id)


@shared_task(
    bind=True, autoretry_for=(EmailDeliveryError,), retry_backoff=True,
    retry_jitter=True, max_retries=TASK_RETRIES,
    name="apps.platforms.notify_link_failures",
)
def notify_link_failures(self):
    try:
        return notify_confirmed_failures()
    except EmailDeliveryError:
        logger.warning("Falló el envío del resumen de enlaces; las marcas siguen pendientes")
        raise
    except (DatabaseOperationalError, InterfaceError, ProgrammingError) as exc:
        # InvalidCursorName llega envuelto por Django como ProgrammingError.
        # No reintentar otros errores de programación (p. ej. columnas ausentes).
        sqlstate = getattr(exc.__cause__, "sqlstate", None)
        if isinstance(exc, ProgrammingError) and sqlstate != "34000":
            raise
        logger.warning(
            "Falló la base de datos del resumen de enlaces; se solicita reintento: "
            "error_type=%s sqlstate=%s retry=%s",
            type(exc).__name__, sqlstate, self.request.retries,
        )
        raise self.retry(exc=exc, countdown=min(2 ** self.request.retries, 60))
