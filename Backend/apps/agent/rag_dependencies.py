"""Identidades y evidencia del catálogo, cargadas por lotes y sin HTTP."""
import hashlib
import json

from django.apps import apps
from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder

from .rag_models import DEPENDENCY_MODELS
from .rag_models import RagDependency


# Contenido usado por el ejemplo. Los cambios de auditoría no invalidan.
# Publicación/borrado se comprueban aparte para permitir aprobar un borrador
# después de publicar su revista, sin modificar el contenido de la revisión.
CONTENT_FIELDS = {
    "program": ("name",), "area": ("name",), "journal": ("issn", "title", "publication_date", "editorial_id"),
    "platform": ("name", "valid_sintaxis_id"),
    "syntax": ("name", "booleans", "parenthesis", "fields"),
    "language": ("abbreviation", "name"), "country": ("abbreviation", "name"),
    "material_type": ("name",), "editorial": ("name",), "institution": ("name",),
    "program_area": ("academic_program_id", "knowledge_area_id"),
    "journal_program": ("journal_id", "academic_program_id"),
    "journal_area": ("journal_id", "knowledge_area_id"),
    "journal_platform": ("journal_id", "platform_id", "start_period", "finish_period", "has_full_text"),
    "journal_language": ("journal_id", "language_id"),
    "journal_material_type": ("journal_id", "material_type_id"),
    "platform_language": ("platform_id", "language_id"),
}
NATURAL_FIELDS = {"journal": "issn", "language": "abbreviation", "country": "abbreviation"}
KIND_BY_MODEL = {label.lower(): kind for kind, label in DEPENDENCY_MODELS.items()}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), cls=DjangoJSONEncoder).encode()).hexdigest()


class DependencySnapshot:
    """Una consulta por tipo y nivel; incluye extremos de relaciones transitivos."""

    def __init__(self, references, *, using="default"):
        self.using = using
        self.objects = {}
        pending = {(kind, pk) for kind, pk in references if pk is not None}
        while pending:
            groups = {}
            for kind, pk in pending:
                if kind not in DEPENDENCY_MODELS:
                    raise ValidationError("Tipo de dependencia no permitido.")
                groups.setdefault(kind, set()).add(pk)
            pending = set()
            for kind, ids in groups.items():
                model = apps.get_model(DEPENDENCY_MODELS[kind])
                rows = model.all_objects.using(using).in_bulk(ids)
                for pk in ids:
                    obj = rows.get(pk)
                    self.objects[kind, pk] = obj
                    if obj is not None:
                        for reference in self.parents(obj):
                            if reference not in self.objects:
                                pending.add(reference)
            pending.difference_update(self.objects)

    @staticmethod
    def parents(obj):
        result = []
        for field in obj._meta.fields:
            if field.is_relation:
                kind = KIND_BY_MODEL.get(field.remote_field.model._meta.label_lower)
                pk = getattr(obj, field.attname)
                if kind and pk is not None:
                    result.append((kind, pk))
        return result

    def source_key(self, kind, pk):
        obj = self.objects.get((kind, pk))
        if obj is None:
            raise ValidationError("La dependencia no existe; se necesita su clave de origen.")
        if hasattr(obj, "name") or kind == "journal":
            field = NATURAL_FIELDS.get(kind, "name")
            identity = str(getattr(obj, field)).strip().casefold()
        else:
            identity = sorted(self.source_key(*reference) for reference in self.parents(obj))
        return kind + ":" + digest(identity)

    def source_hash(self, kind, pk):
        obj = self.objects.get((kind, pk))
        if obj is None:
            return ""
        return digest({field: getattr(obj, field) for field in CONTENT_FIELDS[kind]})

    def check(self, dependencies):
        for dependency in dependencies:
            kind, pk = dependency.kind, dependency.object_id
            obj = self.objects.get((kind, pk))
            if obj is None or obj.deleted_at is not None:
                raise ValidationError("Una dependencia está eliminada, no existe o no está resuelta.")
            if kind == "platform" and obj.status != "publicado":
                raise ValidationError("La plataforma debe estar publicada.")
            if kind == "journal" and (not obj.active or obj.validated_at is None):
                raise ValidationError("La revista debe estar activa y validada.")
            if not dependency.source_hash or dependency.source_hash != self.source_hash(kind, pk):
                raise ValidationError("Cambió el contenido del catálogo; se necesita una nueva revisión humana.")


def capture_dependencies(references, *, using="default"):
    """Capturar objetos vigentes sin validar publicación: las semillas son borradores."""
    references = list(references)
    snapshot = DependencySnapshot(((row["kind"], row.get("object_id")) for row in references), using=using)
    captured = {}
    for row in references:
        kind, pk = row["kind"], row.get("object_id")
        if kind not in DEPENDENCY_MODELS:
            raise ValidationError("Tipo de dependencia no permitido.")
        if snapshot.objects.get((kind, pk)) is None:
            if not row.get("source_key"):
                raise ValidationError("Una dependencia ausente necesita una clave estable.")
            captured[kind, row["source_key"]] = {
                "kind": kind, "object_id": pk, "source_key": row["source_key"], "source_hash": "",
            }
    # Incluir también entidades de los extremos para que su borrado o renombre
    # invalide una dependencia declarada únicamente sobre una relación.
    for (kind, pk), obj in snapshot.objects.items():
        if obj is not None:
            key = snapshot.source_key(kind, pk)
            captured[kind, key] = {"kind": kind, "object_id": pk, "source_key": key,
                                   "source_hash": snapshot.source_hash(kind, pk)}
    return list(captured.values())


def check_revision_dependencies(revision):
    dependencies = list(revision.dependencies.all())
    if revision.scope == "catalog" and not dependencies:
        raise ValidationError("Un ejemplo editorial necesita dependencias explícitas.")
    if revision.scope == "general" and dependencies:
        raise ValidationError("Una guía general no puede tener dependencias editoriales.")
    snapshot = DependencySnapshot(((dep.kind, dep.object_id) for dep in dependencies), using=revision._state.db)
    snapshot.check(dependencies)
    # Las revisiones antiguas sin extremos explícitos no se consideran aptas.
    if set(snapshot.objects) - {(dep.kind, dep.object_id) for dep in dependencies}:
        raise ValidationError("Faltan dependencias de los extremos; proponga una nueva revisión.")
    return snapshot


def dependency_issues(revisions):
    """Guarda local por lotes para la futura recuperación; no selecciona ejemplos."""
    revisions = list(revisions)
    if not revisions:
        return {}
    aliases = {revision._state.db for revision in revisions}
    if len(aliases) != 1:
        raise ValidationError("La comprobación debe utilizar una sola base de datos.")
    dependencies = list(RagDependency.objects.using(aliases.pop()).filter(revision__in=revisions))
    snapshot = DependencySnapshot(((dep.kind, dep.object_id) for dep in dependencies),
                                  using=revisions[0]._state.db)
    grouped = {revision.pk: [] for revision in revisions}
    for dependency in dependencies:
        grouped[dependency.revision_id].append(dependency)
    issues = {}
    for revision in revisions:
        rows = grouped[revision.pk]
        try:
            if revision.scope == "catalog" and not rows:
                raise ValidationError("Faltan dependencias editoriales.")
            if revision.scope == "general" and rows:
                raise ValidationError("Una guía general no admite dependencias editoriales.")
            snapshot.check(rows)
            declared = {(dep.kind, dep.object_id) for dep in rows}
            if any(parent not in declared for row in rows
                   if (obj := snapshot.objects.get((row.kind, row.object_id))) is not None
                   for parent in snapshot.parents(obj)):
                raise ValidationError("Faltan dependencias de los extremos.")
        except ValidationError as exc:
            issues[revision.pk] = exc.messages
    return issues
