"""Importación del lote de entrega autorizado; nunca una autoaprobación general.

El corpus se conserva versionado y se resuelve por claves naturales en cada
instalación. Solo se importa el contenido exacto de este lote, no se generan
ejemplos a partir de futuros registros del catálogo.
"""
import json
from pathlib import Path

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.account.models import User
from apps.catalog.models import SharedAcademicProgramKnowledgeArea
from apps.journal.models import SharedJournalAcademicProgram, SharedJournalPlatform
from apps.journal.services import validate_journal_for_publication
from apps.platforms.services import validate_platform_for_publication
from .rag_dependencies import capture_dependencies, check_revision_dependencies
from .rag_models import RagDependency, RagExample, RagRevision, RagReviewEvent

CORPUS = Path(__file__).parent / "delivery_data" / "catalog-v1.json"
REASON = (
    "Entrega v1: aprobación inicial expresamente autorizada por el responsable del proyecto. "
    "Importada por Sistema; no corresponde a una revisión realizada en el panel "
    "ni concede aprobación automática a futuras propuestas."
)


def resolve_references(row):
    refs = row.get("references")
    if not refs:
        return []
    link = SharedJournalAcademicProgram.objects.select_related("journal", "academic_program").get(
        academic_program__name__iexact=refs["program"], academic_program__deleted_at__isnull=True,
        journal__issn__iexact=refs["journal"], journal__deleted_at__isnull=True,
    )
    platform_link = SharedJournalPlatform.objects.select_related("platform").get(
        journal=link.journal, platform__name__iexact=refs["platform"], platform__deleted_at__isnull=True)
    validate_platform_for_publication(platform_link.platform, require_draft=False)
    validate_journal_for_publication(link.journal)
    areas = SharedAcademicProgramKnowledgeArea.objects.filter(
        academic_program=link.academic_program, knowledge_area__deleted_at__isnull=True,
        knowledge_area__name__in=refs["areas"],
    )
    if areas.count() != len(refs["areas"]):
        raise ValidationError("Las áreas del programa del lote ya no coinciden con el catálogo.")
    return [{"kind": "journal_program", "object_id": link.pk},
            {"kind": "journal_platform", "object_id": platform_link.pk}] + [
                {"kind": "program_area", "object_id": pk} for pk in areas.values_list("pk", flat=True)]


def _fingerprints(rows):
    return {(row["kind"], row["source_key"], row["source_hash"]) for row in rows}


@transaction.atomic
def import_example(row, actor):
    # Bloquear antes de comprobar el estado: no competir con la revisión humana.
    example = RagExample.objects.select_for_update().filter(key=row["key"]).first()
    if example and (example.status != "draft" or example.created_by_id is not None
                    or example.seed_source != row["source"]):
        return False
    dependencies = capture_dependencies(resolve_references(row))
    expected = RagRevision(**row["content"])
    if example:
        revisions = list(example.revisions.all())
        if len(revisions) != 1:
            return False
        revision = revisions[0]
        if (revision.number != 1 or revision.review_status != "pending" or revision.proposed_by_id is not None
                or revision.content_hash != expected.calculate_hash()
                or revision.calculate_hash() != revision.content_hash
                or _fingerprints(revision.dependencies.values("kind", "source_key", "source_hash")) != _fingerprints(dependencies)
                or example.review_events.exclude(action="seeded", actor__isnull=True).exists()):
            return False
    else:
        example = RagExample.objects.create(key=row["key"], seed_source=row["source"])
        revision = RagRevision.objects.create(example=example, number=1, **row["content"])
        for dependency in dependencies:
            RagDependency.objects.create(revision=revision, **dependency)
        RagReviewEvent.objects.create(example=example, revision=revision, action="seeded", reason=REASON, actor=actor)
    check_revision_dependencies(revision)
    now = timezone.now()
    # Excepción acotada al lote versionado autorizado. El servicio de revisión
    # y sus permisos permanecen obligatorios para cualquier otra aprobación.
    RagRevision.objects.filter(pk=revision.pk).update(
        review_status="approved", approved_by=actor, approved_at=now)
    RagExample.objects.filter(pk=example.pk).update(
        status="approved", active_revision=revision, review_reason="", updated_at=now)
    RagReviewEvent.objects.create(example=example, revision=revision, action="approved", actor=actor, reason=REASON)
    return True


def load_delivery():
    payload = json.loads(CORPUS.read_text())
    actor = User.objects.get(code=0)
    approved = preserved = 0
    unavailable = []
    for row in payload["examples"]:
        try:
            if import_example(row, actor):
                approved += 1
            else:
                preserved += 1
        except (ValidationError, SharedJournalAcademicProgram.DoesNotExist,
                SharedJournalPlatform.DoesNotExist) as exc:
            unavailable.append((row["key"], type(exc).__name__))
    return {"approved": approved, "preserved": preserved, "unavailable": unavailable,
            "keys": [row["key"] for row in payload["examples"]]}
