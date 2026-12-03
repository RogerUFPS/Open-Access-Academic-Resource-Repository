"""Solicitudes de verificación de enlaces (rondas) desde la API.

Responsabilidad única: crear o reutilizar la ronda adecuada (con su alcance,
prioridad e Idempotency-Key) y publicar UNA vez su planificación. Qué enlaces
entran y en qué orden lo decide ``link_queue``.
"""

from __future__ import annotations

from django.db import IntegrityError, transaction
from kombu.exceptions import OperationalError

from . import models
from .tasks import dispatch_link_checks

Mode = models.LinkCheckRun.Mode


class IdempotencyConflict(Exception):
    """La Idempotency-Key ya se usó para otra operación."""


def _existing_run(mode, user, idempotency_key):
    if idempotency_key:
        request = models.LinkCheckRequest.objects.select_related("run").filter(
            requested_by=user, idempotency_key=idempotency_key,
        ).first()
        if request:
            return request.run
    if mode in models.LinkCheckRun.GLOBAL_MODES:
        return models.LinkCheckRun.objects.filter(
            mode=mode, finished_at__isnull=True,
        ).order_by("pk").first()
    return None


def _raise_priority(run: models.LinkCheckRun, priority: int) -> None:
    """Una ronda global ya activa pedida con más prioridad se vuelve a planificar.

    Planificar de nuevo es seguro: la cola deduplica y solo sube prioridades.
    """
    # Condicional en la base: si dos solicitudes la suben a la vez, solo una
    # reinicia el despacho.
    raised = models.LinkCheckRun.objects.filter(
        pk=run.pk, priority__lt=priority, finished_at__isnull=True,
    ).update(priority=priority, planned=False, dispatch_task_id="")
    if raised:
        run.priority, run.planned, run.dispatch_task_id = priority, False, ""


def request_run(
    *,
    mode: str,
    user,
    priority: int,
    idempotency_key: str | None = None,
    platform=None,
    journal=None,
    link_ids=(),
) -> models.LinkCheckRun:
    """Ronda para la solicitud: reutiliza la activa (global) o la de la misma key."""
    scope = {"platform": platform, "journal": journal, "link_ids": list(link_ids)}
    try:
        with transaction.atomic():
            run = _existing_run(mode, user, idempotency_key)
            if run is None:
                run = models.LinkCheckRun.objects.create(
                    mode=mode, requested_by=user, priority=priority, **scope,
                )
            elif run.mode != mode:
                raise IdempotencyConflict
            else:
                _raise_priority(run, priority)
            if idempotency_key:
                models.LinkCheckRequest.objects.get_or_create(
                    requested_by=user, idempotency_key=idempotency_key,
                    defaults={"mode": mode, "run": run},
                )
        return run
    except IntegrityError:
        # Otra solicitud ganó la ronda activa del modo o la key: se reutiliza.
        run = _existing_run(mode, user, idempotency_key)
        if run is None:
            raise
        if run.mode != mode:
            raise IdempotencyConflict from None
        _raise_priority(run, priority)
        if idempotency_key:
            models.LinkCheckRequest.objects.get_or_create(
                requested_by=user, idempotency_key=idempotency_key,
                defaults={"mode": mode, "run": run},
            )
        return run


@transaction.atomic
def dispatch(run_id: int) -> models.LinkCheckRun:
    """Publica una sola vez la planificación de la ronda, con su prioridad.

    El lock serializa reintentos sobre la misma ronda. Si el broker no confirma
    un identificador, la ronda queda reintentable (dispatch_task_id vacío).
    """
    run = models.LinkCheckRun.objects.select_for_update().get(pk=run_id)
    if not run.dispatch_task_id:
        task_id = dispatch_link_checks.apply_async(args=(run.pk,), priority=run.priority).id
        if not isinstance(task_id, str) or not task_id.strip():
            raise OperationalError("Celery no confirmó un identificador de despacho válido.")
        run.dispatch_task_id = task_id
        run.save(update_fields=["dispatch_task_id"])
    return run
