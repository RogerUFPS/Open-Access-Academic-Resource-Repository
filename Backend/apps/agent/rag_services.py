"""Operaciones de dominio transaccionales del RAG supervisado."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.account.permissions import has_permission
from .rag_models import RagDependency, RagExample, RagRevision, RagReviewEvent
from .rag_dependencies import capture_dependencies, check_revision_dependencies


def require_permission(actor, action):
    if (not actor or not actor.is_authenticated or not actor.is_active
            or actor.force_password_change or actor.pending_superadmin
            or not has_permission(actor, "agent", "rag-examples", action)):
        raise PermissionDenied("No tiene permiso para esta operación del RAG.")


@transaction.atomic
def propose_revision(*, actor, content, dependencies=(), example=None, key=None):
    require_permission(actor, "propose")
    if example is None:
        example = RagExample(key=key, created_by=actor)
        example.full_clean()
        example.save()
    else:
        example = RagExample.objects.select_for_update().get(pk=example.pk)
    number = (example.revisions.aggregate(number=Max("number"))["number"] or 0) + 1
    # Los campos editoriales y de aprobación no se aceptan desde el proponente.
    allowed = {"stage", "scope", "language", "user_message", "context", "expected_response", "guidance"}
    if set(content) - allowed:
        raise ValidationError("La propuesta contiene campos no editables.")
    revision = RagRevision.objects.create(example=example, number=number, proposed_by=actor, **content)
    for dependency in capture_dependencies(dependencies):
        RagDependency.objects.create(revision=revision, **dependency)
    if revision.scope == "general" and revision.dependencies.exists():
        raise ValidationError("Una guía general no puede declarar dependencias editoriales.")
    RagReviewEvent.objects.create(example=example, revision=revision, actor=actor, action="proposed")
    return revision


@transaction.atomic
def approve_revision(*, actor, revision, reason=""):
    require_permission(actor, "approve")
    example = RagExample.objects.select_for_update().get(pk=revision.example_id)
    revision = RagRevision.objects.select_for_update().get(pk=revision.pk, example=example)
    if revision.review_status != "pending":
        raise ValidationError("Esta revisión ya fue aprobada.")
    if example.active_revision_id and example.active_revision.number >= revision.number:
        raise ValidationError("No se puede reemplazar una aprobación por una revisión anterior.")
    check_revision_dependencies(revision)
    now = timezone.now()
    RagRevision.objects.filter(pk=revision.pk).update(
        review_status="approved", approved_by=actor, approved_at=now,
    )
    revision.refresh_from_db()
    example.active_revision = revision
    example.status = RagExample.Status.APPROVED
    example.review_reason = ""
    example.full_clean()
    example.save(update_fields=["active_revision", "status", "review_reason", "updated_at"])
    RagReviewEvent.objects.create(example=example, revision=revision, actor=actor, action="approved", reason=reason.strip())
    from .rag_tasks import schedule_index
    transaction.on_commit(lambda: schedule_index(revision.pk))
    return revision


@transaction.atomic
def review_example(*, actor, example, action, reason):
    """Confirmar, suspender o retirar requiere una decisión humana explícita."""
    require_permission(actor, "approve")
    if action not in {"confirmed", "suspended", "retired"} or not reason.strip():
        raise ValidationError("Indique una decisión válida y su explicación.")
    example = RagExample.objects.select_for_update().get(pk=example.pk)
    revision = example.active_revision or example.revisions.order_by("-number").first()
    if revision is None:
        raise ValidationError("No existe una revisión para evaluar.")
    if action == "confirmed":
        if example.status == "retired":
            raise ValidationError("Un ejemplo retirado requiere una propuesta nueva y su aprobación.")
        content = {name: getattr(revision, name) for name in (
            "stage", "scope", "language", "user_message", "context", "expected_response", "guidance",
        )}
        references = list(revision.dependencies.values("kind", "object_id", "source_key"))
        # Confirmar crea una versión nueva: no reescribe el contenido histórico
        # ni modifica las huellas de dependencias de una revisión aprobada.
        number = (example.revisions.aggregate(number=Max("number"))["number"] or 0) + 1
        revision = RagRevision.objects.create(example=example, number=number, proposed_by=actor, **content)
        for dependency in capture_dependencies(references):
            RagDependency.objects.create(revision=revision, **dependency)
        revision = approve_revision(actor=actor, revision=revision)
    else:
        if example.status == "retired":
            raise ValidationError("El ejemplo ya está retirado.")
        example.status = action if action == "suspended" else "retired"
        example.review_reason = reason.strip()
        example.save(update_fields=["status", "review_reason", "updated_at"])
    RagReviewEvent.objects.create(example=example, revision=revision, actor=actor,
                                 action=action, reason=reason.strip())
    return revision
