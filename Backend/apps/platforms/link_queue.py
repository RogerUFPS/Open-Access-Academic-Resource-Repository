"""Cola de verificación de enlaces con prioridad y deduplicación.

Responsabilidad única: decidir QUÉ enlaces quedan pendientes y con qué
prioridad. La comprobación HTTP sigue en ``services.check_link_context``.

- La tabla ``LinkCheckQueueItem`` es la fuente de verdad: un enlace pendiente
  a la vez. RabbitMQ transporta un mensaje por enlace con su prioridad.
- RabbitMQ no permite modificar ni retirar un mensaje ya encolado. Por eso,
  subir la prioridad publica un mensaje nuevo y el anterior se descarta al
  llegar: el worker solo trabaja si la prioridad del mensaje coincide con la
  de la fila.
- Los mensajes se publican después del commit, para que el worker siempre
  encuentre la fila que se le anuncia.

Ver Backend/docs/MONITOREO_ENLACES.md §12.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import timedelta
from functools import partial

from django.db import IntegrityError, transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from . import models, services

logger = logging.getLogger(__name__)

# Prioridades de RabbitMQ (mayor = antes). La cola admite 0–10.
PRIORITY_AUTOMATIC = 1  # Beat y cosecha
PRIORITY_BULK = 5  # manual masiva: todo, fallidos, caídas, una plataforma
PRIORITY_SPECIFIC = 9  # manual específica: enlaces, una revista, una URL
MAX_PRIORITY = 10

# Un enlace "en proceso" cuyo worker no terminó en este tiempo se considera
# abandonado (contenedor reiniciado) y puede retomarse.
CLAIM_TIMEOUT = timedelta(minutes=10)

Mode = models.LinkCheckRun.Mode
Context = tuple[int, int | None]  # (platform_id, journal_platform_id)


def run_contexts(run: models.LinkCheckRun) -> QuerySet:
    """Contextos (platform_id, journal_platform_id) vigentes del alcance de la ronda."""
    if run.mode == Mode.FAILED:
        logs = services.pending_link_retries()
    elif run.mode == Mode.CONFIRMED:
        logs = services.confirmed_link_failures()
    else:
        logs = services.current_link_logs()
        if run.mode == Mode.PLATFORM:
            logs = logs.filter(platform_id=run.platform_id)
        elif run.mode == Mode.JOURNAL:
            # La URL de la revista en cada plataforma y la URL general de esas
            # plataformas: las dos deciden si la asociación sirve para publicar.
            logs = logs.filter(
                Q(journal_platform__journal_id=run.journal_id)
                | Q(
                    journal_platform__isnull=True,
                    platform__journal_links__journal_id=run.journal_id,
                    platform__journal_links__deleted_at__isnull=True,
                )
            )
        elif run.mode == Mode.LINKS:
            logs = logs.filter(pk__in=run.link_ids)
    return logs.values_list("platform_id", "journal_platform_id").distinct()


def _item_lookup(platform_id: int, journal_platform_id: int | None) -> dict:
    if journal_platform_id is None:
        return {"platform_id": platform_id, "journal_platform__isnull": True}
    return {"journal_platform_id": journal_platform_id}


def _claim_is_live(item: models.LinkCheckQueueItem, now) -> bool:
    return item.claimed_at is not None and now - item.claimed_at < CLAIM_TIMEOUT


@dataclass
class EnqueueResult:
    published: int = 0
    # Rondas que cedieron un enlace a esta (subida de prioridad). Si era su
    # último pendiente, deben cerrarse aquí: ningún worker lo hará por ellas.
    displaced_run_ids: set[int] = field(default_factory=set)


def _upsert(
    run: models.LinkCheckRun, context: Context,
) -> tuple[models.LinkCheckQueueItem | None, int | None]:
    """Anota el enlace o sube su prioridad.

    Devuelve (fila a publicar o None, ronda desplazada o None).
    """
    platform_id, journal_platform_id = context
    for _ in range(2):  # un reintento si otra petición crea la misma fila a la vez
        try:
            with transaction.atomic():
                item = (
                    models.LinkCheckQueueItem.objects.select_for_update()
                    .filter(**_item_lookup(platform_id, journal_platform_id))
                    .first()
                )
                if item is None:
                    return models.LinkCheckQueueItem.objects.create(
                        platform_id=platform_id,
                        journal_platform_id=journal_platform_id,
                        run=run,
                        priority=run.priority,
                    ), None
                if _claim_is_live(item, timezone.now()) or item.priority >= run.priority:
                    return None, None  # se está verificando, o ya va igual o antes
                displaced = item.run_id if item.run_id != run.pk else None
                item.priority = run.priority
                item.run = run
                item.claimed_at = None
                item.save(update_fields=["priority", "run", "claimed_at"])
                return item, displaced
        except IntegrityError:
            continue
    return None, None


def _publish(item_id: int, priority: int) -> None:
    from .tasks import check_queued_link  # tasks importa este módulo

    check_queued_link.apply_async(args=(item_id, priority), priority=priority)


def enqueue(run: models.LinkCheckRun, contexts: Iterable[Context]) -> EnqueueResult:
    """Pone en cola los contextos de la ronda (mensajes publicados tras el commit)."""
    result = EnqueueResult()
    for context in contexts:
        item, displaced = _upsert(run, context)
        if displaced is not None:
            result.displaced_run_ids.add(displaced)
        if item is None:
            continue
        transaction.on_commit(partial(_publish, item.pk, item.priority))
        result.published += 1
    return result


def claim(item_id: int, priority: int) -> models.LinkCheckQueueItem | None:
    """Toma el enlace si el mensaje sigue vigente; None si hay que descartarlo."""
    now = timezone.now()
    with transaction.atomic():
        # Solo se bloquea la fila de la cola: PostgreSQL no admite FOR UPDATE
        # sobre el lado anulable de un LEFT JOIN (journal_platform, requested_by).
        item = (
            models.LinkCheckQueueItem.objects.select_for_update(of=("self",))
            .select_related("platform", "journal_platform__journal", "run__requested_by")
            .filter(pk=item_id)
            .first()
        )
        if item is None or item.priority != priority or _claim_is_live(item, now):
            return None
        item.claimed_at = now
        item.save(update_fields=["claimed_at"])
        return item


def release(item: models.LinkCheckQueueItem) -> None:
    """Devuelve el enlace a pendiente tras un error inesperado (Celery reintenta)."""
    models.LinkCheckQueueItem.objects.filter(
        pk=item.pk, claimed_at=item.claimed_at,
    ).update(claimed_at=None)


def finish(item: models.LinkCheckQueueItem) -> int | None:
    """Tacha el enlace verificado. Devuelve la ronda a la que pertenecía.

    Solo borra si sigue siendo la toma de este worker. Si la toma venció y otro
    worker la retomó, ese otro worker es quien la tacha.
    """
    deleted, _ = models.LinkCheckQueueItem.objects.filter(
        pk=item.pk, claimed_at=item.claimed_at,
    ).delete()
    return item.run_id if deleted else None


def pending_count(run_id: int) -> int:
    return models.LinkCheckQueueItem.objects.filter(run_id=run_id).count()
