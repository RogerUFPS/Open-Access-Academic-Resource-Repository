"""Ayudas de test para la verificación asíncrona de enlaces (sin RabbitMQ ni red).

Solo para tests: los endpoints encolan (202) y estas funciones hacen en el
mismo proceso lo que haría el worker.
"""

from contextlib import contextmanager
from unittest.mock import patch

DISPATCH = "apps.platforms.link_runs.dispatch_link_checks.apply_async"


@contextmanager
def accept_link_check_requests():
    """Los endpoints responden 202 sin publicar la ronda en RabbitMQ."""
    with patch(DISPATCH) as dispatch:
        dispatch.return_value.id = "test-dispatch"
        yield dispatch


def run_link_check_round(run_id: int) -> None:
    """Planifica la ronda y verifica sus enlaces como el worker (mayor prioridad primero)."""
    from . import models, tasks

    with (
        patch("apps.platforms.link_queue._publish"),
        patch("apps.platforms.tasks.notify_link_failures.delay"),
    ):
        tasks.dispatch_link_checks.run(run_id)
        pending = (
            models.LinkCheckQueueItem.objects.filter(run_id=run_id)
            .order_by("-priority", "pk")
            .values_list("pk", "priority")
        )
        for item_id, priority in list(pending):
            tasks.check_queued_link.run(item_id, priority)
