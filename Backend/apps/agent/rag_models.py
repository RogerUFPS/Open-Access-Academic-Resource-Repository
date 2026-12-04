"""Persistencia del RAG supervisado; todavía no participa en las consultas."""
import hashlib
import json
import math
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models, transaction
from django.db.models import Q
from pgvector.django import VectorField


sha256_validator = RegexValidator(r"^[a-f0-9]{64}$", "Se requiere una huella SHA-256.")


class RagExample(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Borrador"
        APPROVED = "approved", "Aprobado"
        SUSPENDED = "suspended", "Pendiente de revisión"
        RETIRED = "retired", "Retirado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    key = models.SlugField(max_length=160, unique=True)
    seed_source = models.CharField(max_length=80, blank=True, editable=False)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    active_revision = models.ForeignKey(
        "agent.RagRevision", null=True, blank=True, on_delete=models.PROTECT,
        related_name="active_for_examples",
    )
    review_reason = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="rag_examples_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~Q(status="approved") | Q(active_revision__isnull=False),
                name="rag_approved_has_revision",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["draft", "approved", "suspended", "retired"]),
                name="rag_example_valid_status",
            ),
        ]

    def clean(self):
        super().clean()
        if self.active_revision_id:
            revision = self.active_revision
            if revision.example_id != self.pk or revision.review_status != "approved":
                raise ValidationError({"active_revision": "Debe ser una revisión aprobada de este ejemplo."})


class RagRevision(models.Model):
    class Stage(models.TextChoices):
        CLARIFICATION = "clarification", "Aclaración"
        RECOMMENDATION = "recommendation", "Recomendación"
        ABSTENTION = "abstention", "Abstención"

    class Scope(models.TextChoices):
        GENERAL = "general", "Guía general sin dependencias editoriales"
        CATALOG = "catalog", "Depende del catálogo"

    example = models.ForeignKey(RagExample, on_delete=models.PROTECT, related_name="revisions")
    number = models.PositiveIntegerField()
    stage = models.CharField(max_length=16, choices=Stage.choices)
    scope = models.CharField(max_length=8, choices=Scope.choices, default=Scope.GENERAL)
    language = models.CharField(max_length=2, choices=[("es", "Español"), ("en", "Inglés"), ("pt", "Portugués")])
    user_message = models.TextField()
    context = models.JSONField(default=dict, blank=True)
    expected_response = models.JSONField(default=dict)
    guidance = models.TextField()
    content_hash = models.CharField(max_length=64, validators=[sha256_validator], editable=False)
    review_status = models.CharField(max_length=8, choices=[("pending", "Pendiente"), ("approved", "Aprobada")], default="pending")
    proposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="rag_revisions_proposed",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="rag_revisions_approved",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def calculate_hash(self):
        content = {name: getattr(self, name) for name in (
            "stage", "scope", "language", "user_message", "context", "expected_response", "guidance",
        )}
        return hashlib.sha256(json.dumps(content, ensure_ascii=False, sort_keys=True,
                                         separators=(",", ":"), allow_nan=False).encode()).hexdigest()

    def clean(self):
        super().clean()
        if not self.user_message.strip() or not self.guidance.strip():
            raise ValidationError("El mensaje y la guía no pueden estar vacíos.")
        if not isinstance(self.context, dict) or not isinstance(self.expected_response, dict) or not self.expected_response:
            raise ValidationError("El contexto y la respuesta deben ser objetos; la respuesta no puede estar vacía.")

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Las revisiones son inmutables; proponga una nueva versión.")
        if self.review_status != "pending" or self.approved_by_id is not None or self.approved_at is not None:
            raise ValidationError("Las revisiones nacen pendientes; la aprobación requiere el servicio de revisión.")
        self.content_hash = self.calculate_hash()
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Las revisiones se conservan; retire el ejemplo en lugar de borrarlas.")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["example", "number"], name="rag_revision_number_unique"),
            models.CheckConstraint(condition=Q(number__gte=1), name="rag_revision_positive_number"),
            models.CheckConstraint(
                condition=(Q(review_status="pending", approved_by__isnull=True, approved_at__isnull=True)
                           | Q(review_status="approved", approved_by__isnull=False, approved_at__isnull=False)),
                name="rag_revision_approval_metadata",
            ),
        ]


# Referencias explícitas; sobreviven a un borrado físico para conservar historia.
# La aprobación comprueba existencia, publicación y extremos de cada relación.
DEPENDENCY_MODELS = {
    "program": "catalog.AcademicProgram", "area": "catalog.KnowledgeArea",
    "journal": "journal.Journal", "platform": "platforms.Platform",
    "syntax": "platforms.ValidSintaxis", "language": "catalog.Language",
    "country": "catalog.Country", "material_type": "catalog.MaterialType",
    "editorial": "catalog.Editorial", "institution": "catalog.Institution",
    "program_area": "catalog.SharedAcademicProgramKnowledgeArea",
    "journal_program": "journal.SharedJournalAcademicProgram",
    "journal_area": "journal.SharedJournalKnowledgeArea",
    "journal_platform": "journal.SharedJournalPlatform",
    "journal_language": "journal.SharedJournalLanguage",
    "journal_material_type": "journal.SharedJournalMaterialType",
    "platform_language": "platforms.SharedPlatformLanguage",
}


class RagDependency(models.Model):
    revision = models.ForeignKey(RagRevision, on_delete=models.PROTECT, related_name="dependencies")
    kind = models.CharField(max_length=32, choices=[(key, key) for key in DEPENDENCY_MODELS])
    object_id = models.PositiveBigIntegerField(null=True, blank=True)
    source_key = models.CharField(max_length=500)
    source_hash = models.CharField(max_length=64, blank=True, validators=[sha256_validator])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["revision", "kind", "object_id"], name="rag_dependency_unique"),
            models.CheckConstraint(condition=Q(object_id__isnull=True) | Q(object_id__gte=1), name="rag_dependency_positive_id"),
        ]
        indexes = [models.Index(fields=["kind", "object_id"], name="rag_dependency_target")]

    def save(self, *args, **kwargs):
        using = kwargs.get("using") or self._state.db or "default"
        with transaction.atomic(using=using):
            if not self._state.adding:
                original_revision_id = type(self).objects.using(using).values_list("revision_id", flat=True).get(pk=self.pk)
                if original_revision_id != self.revision_id:
                    raise ValidationError("Una dependencia no puede trasladarse a otra revisión.")
            revision = RagRevision.objects.using(using).select_for_update().get(pk=self.revision_id)
            if revision.review_status == "approved":
                raise ValidationError("Las dependencias aprobadas son inmutables.")
            self.full_clean()
            return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        using = kwargs.get("using") or self._state.db or "default"
        with transaction.atomic(using=using):
            revision = RagRevision.objects.using(using).select_for_update().get(pk=self.revision_id)
            if revision.review_status == "approved":
                raise ValidationError("Las dependencias aprobadas son inmutables.")
            return super().delete(*args, **kwargs)


class RagEmbedding(models.Model):
    revision = models.ForeignKey(RagRevision, on_delete=models.PROTECT, related_name="embeddings")
    model_name = models.CharField(max_length=160, default="intfloat/multilingual-e5-small")
    model_revision = models.CharField(max_length=128)
    input_hash = models.CharField(max_length=64, validators=[sha256_validator])
    vector = VectorField(dimensions=384)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["revision", "model_name", "model_revision"], name="rag_embedding_revision_unique",
        )]

    def clean(self):
        super().clean()
        if self.input_hash != self.revision.content_hash:
            raise ValidationError({"input_hash": "El embedding no corresponde al contenido de esta revisión."})
        if self.vector is None or len(self.vector) != 384 or not all(math.isfinite(float(x)) for x in self.vector):
            raise ValidationError({"vector": "Se requieren 384 componentes finitos."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class RagReviewEvent(models.Model):
    example = models.ForeignKey(RagExample, on_delete=models.PROTECT, related_name="review_events")
    revision = models.ForeignKey(RagRevision, on_delete=models.PROTECT, related_name="review_events")
    action = models.CharField(max_length=16, choices=[
        ("proposed", "Propuesta"), ("approved", "Aprobación"), ("seeded", "Borrador inicial"),
        ("suspended", "Suspensión"), ("confirmed", "Confirmación humana"), ("retired", "Retirada"),
    ])
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                              on_delete=models.PROTECT, related_name="rag_review_events")
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("El historial de revisión es inmutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("El historial de revisión es inmutable.")
