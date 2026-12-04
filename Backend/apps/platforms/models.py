from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from apps.core.models import AuditableModel
from apps.core.utils.crypto import decrypt_api_key, encrypt_api_key

from apps.catalog.models import (
    AcademicProgram,
    Country,
    Institution,
    KnowledgeArea,
    Language,
    MaterialType,
)


class ValidSintaxis(AuditableModel):

    name = models.CharField(max_length=150)
    booleans = models.JSONField(
        default=list,
        help_text="Lista de operadores booleanos admitidos. Ej: ['AND', 'OR', 'NOT']"
    )
    parenthesis = models.BooleanField(
        default=True,
        help_text="Indica si la plataforma soporta agrupación por paréntesis."
    )
    fields = models.JSONField(
        default=dict,
        help_text="Mapeo de campos admitidos. Ej: {'title': 'ti', 'language': 'la'}"
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="unique_valid_sintaxis_name_ci",
            )
        ]

    def __str__(self):
        return self.name


class Platform(AuditableModel):
    
    class Status(models.TextChoices):
        BORRADOR = "borrador", "Borrador"
        PUBLICADO = "publicado", "Publicado"
        OBSOLETO = "obsoleto", "Obsoleto"

    name = models.CharField(max_length=255)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.BORRADOR,
        help_text="Estado del ciclo de vida de la ficha."
    )
    base_api_url = models.URLField(
        max_length=500,
        null=True,
        blank=True,
        help_text="URL base de la API para cosecha automatizada.",
    )
    is_harvestable = models.BooleanField(
        default=False,
        help_text=(
            "Indica si el sistema dispone de un mecanismo de cosecha "
            "para esta plataforma."
        ),
    )
    encrypted_api_key = models.TextField(null=True, blank=True)
    url_image = models.URLField(max_length=500, null=True, blank=True)
    url_image_thumbnail = models.URLField(
        max_length=500,
        null=True,
        blank=True,
        help_text="URL de la miniatura optimizada de la imagen.",
    )
    
    start_period = models.DateField(
        null=True,
        blank=True,
        help_text="Fecha o período inicial de cobertura."
    )
    finish_period = models.DateField(
        null=True,
        blank=True,
        help_text="Fecha o período final de cobertura (vacío si continúa activo)."
    )
    
    requires_registration = models.BooleanField(
        default=False,
        help_text="Indica si el usuario debe crear cuenta para consultar."
    )
    has_access_text = models.BooleanField(
        default=False,
        help_text="Indica si ofrece acceso a texto completo."
    )

    validated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="validated_platforms",
    )
    validated_at = models.DateTimeField(null=True, blank=True)

    valid_sintaxis = models.ForeignKey(
        ValidSintaxis,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="platforms",
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="unique_platform_name_ci",
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.get_status_display()})"

    def clean(self):
        super().clean()
        errors = {}
        if self.start_period is None:
            errors["start_period"] = "La fecha de registro es obligatoria."
        if (
            self.start_period is not None
            and self.finish_period is not None
            and self.finish_period < self.start_period
        ):
            errors["finish_period"] = (
                "La fecha de obsolescencia no puede ser anterior "
                "a la fecha de registro."
            )
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        today = timezone.localdate()
        normalized_start = False
        if self._state.adding:
            self.start_period = today
            self.finish_period = None
        elif self.start_period is None:
            self.start_period = (
                timezone.localtime(self.created_at).date()
                if self.created_at is not None
                else today
            )
            normalized_start = True

        self.clean()
        if normalized_start and kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = [
                *kwargs["update_fields"],
                "start_period",
            ]
        return super().save(*args, **kwargs)

    def restore(self):
        super().restore()
        self.finish_period = None
        self.save(update_fields=["finish_period"])

    def set_api_key(self, raw_key: str | None):
        """Cifra y asigna la API Key en el campo encrypted_api_key."""
        self.encrypted_api_key = encrypt_api_key(raw_key) if raw_key else None

    def get_api_key(self) -> str:
        """Descifra y retorna la API Key en texto plano."""
        if not self.encrypted_api_key:
            return ""
        return decrypt_api_key(self.encrypted_api_key)


class LinkCheckLog(AuditableModel):
    class CheckReason(models.TextChoices):
        """Motivo legible del resultado de una comprobación.

        Vacío cuando el enlace respondió sin observaciones o aún no se
        verificó. ``INCOMPLETE_CERTIFICATE`` es la única observación de un
        enlace disponible: el resto explica por qué no lo está.
        """

        INCOMPLETE_CERTIFICATE = "incomplete_certificate", "Certificado incompleto (el navegador lo acepta)"
        HTTP_ERROR = "http_error", "El servidor respondió con error"
        CERTIFICATE_HOSTNAME = "certificate_hostname", "Certificado no válido para este dominio"
        CERTIFICATE_EXPIRED = "certificate_expired", "Certificado vencido"
        CERTIFICATE_SELF_SIGNED = "certificate_self_signed", "Certificado autofirmado"
        CERTIFICATE_INVALID = "certificate_invalid", "Certificado no válido"
        CONNECT_TIMEOUT = "connect_timeout", "El servidor no respondió a la conexión"
        READ_TIMEOUT = "read_timeout", "El servidor tardó demasiado en responder"
        DNS_ERROR = "dns_error", "El dominio no existe o no se pudo resolver"
        CONNECTION_ERROR = "connection_error", "No se pudo conectar con el servidor"
        BLOCKED_DESTINATION = "blocked_destination", "Destino no permitido (red privada o local)"

    platform = models.ForeignKey(
        Platform,
        on_delete=models.PROTECT,
        related_name="link_check_logs",
    )
    journal_platform = models.ForeignKey(
        "journal.SharedJournalPlatform",
        on_delete=models.PROTECT,
        related_name="link_check_logs",
        null=True,
        blank=True,
        help_text=(
            "Relación revista-plataforma cuando la URL pertenece a una "
            "revista dentro de una plataforma. Vacío para la URL pública "
            "general de la plataforma."
        ),
    )
    url = models.URLField(max_length=500)
    fail_count = models.PositiveIntegerField(
        default=0,
        help_text="Número consecutivo de comprobaciones fallidas."
    )
    http_status_code = models.IntegerField(null=True, blank=True)
    is_active = models.BooleanField(
        default=False,
        help_text=(
            "Indica si el enlace respondió correctamente. Solo representa "
            "disponibilidad cuando last_check no es nulo."
        )
    )
    last_check = models.DateTimeField(null=True, blank=True)
    check_reason = models.CharField(
        max_length=32,
        choices=CheckReason.choices,
        blank=True,
        default="",
        help_text="Motivo del resultado de la comprobación (vacío si no hay observaciones).",
    )
    failure_notified_at = models.DateTimeField(null=True, blank=True)
    # Ronda que produjo este evento. Sirve para no notificar resultados de una
    # ronda que todavía no termina; null en eventos anteriores a la cola.
    check_run = models.ForeignKey(
        "LinkCheckRun", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="results",
    )

    class Meta:
        ordering = ["-created_at", "-pk"]
        # Sirven a services.current_link_logs(): buscan el registro más
        # reciente de cada contexto (URL general o relación revista-plataforma).
        indexes = [
            models.Index(
                fields=["platform", "-created_at", "-id"],
                condition=models.Q(journal_platform__isnull=True),
                name="link_log_platform_latest",
            ),
            models.Index(
                fields=["journal_platform", "-created_at", "-id"],
                condition=models.Q(journal_platform__isnull=False),
                name="link_log_journal_latest",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(last_check__isnull=False)
                    | models.Q(is_active=False)
                ),
                name="link_log_active_requires_check",
            ),
        ]

    def clean(self):
        super().clean()

        if self.last_check is None and self.is_active:
            raise ValidationError({
                "is_active": (
                    "Un enlace no puede estar disponible antes de ser verificado."
                )
            })

        if (
            self.journal_platform_id is not None
            and self.platform_id != self.journal_platform.platform_id
        ):
            raise ValidationError({
                "journal_platform": (
                    "La relación revista-plataforma debe pertenecer a la "
                    "misma plataforma del registro de verificación."
                )
            })

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"LinkCheck: {self.platform.name} - Status: {self.http_status_code} (Fails: {self.fail_count})"


# ==============================================================================
# COORDINACIÓN INTERNA DE COMPROBACIONES ASÍNCRONAS
# ==============================================================================

class LinkCheckRun(models.Model):
    """Una solicitud de verificación (manual o de Beat) y su alcance.

    La ronda solo planifica: anota sus enlaces en ``LinkCheckQueueItem`` y
    termina cuando ya no le queda ninguno pendiente. Coordinación persistente
    sin depender de un result backend de Celery.
    """

    class Mode(models.TextChoices):
        ALL = "all", "Total"
        FAILED = "failed", "Reintentos (1–4 fallos)"
        CONFIRMED = "confirmed", "Caídas confirmadas"
        PLATFORM = "platform", "Una plataforma"
        JOURNAL = "journal", "Una revista"
        LINKS = "links", "Enlaces seleccionados"

    # Alcances globales: una sola ronda activa por modo (se reutiliza).
    GLOBAL_MODES = (Mode.ALL, Mode.FAILED, Mode.CONFIRMED)

    mode = models.CharField(max_length=10, choices=Mode.choices)
    priority = models.PositiveSmallIntegerField(
        default=1,
        help_text="Prioridad en la cola: 9 manual específica, 5 manual masiva, 1 automática.",
    )
    platform = models.ForeignKey(
        Platform, on_delete=models.CASCADE, null=True, blank=True,
        related_name="link_check_runs",
        help_text="Alcance de una ronda 'platform'.",
    )
    journal = models.ForeignKey(
        "journal.Journal", on_delete=models.CASCADE, null=True, blank=True,
        related_name="link_check_runs",
        help_text="Alcance de una ronda 'journal'.",
    )
    link_ids = models.JSONField(
        default=list, blank=True,
        help_text="Alcance de una ronda 'links': IDs de LinkCheckLog vigentes.",
    )
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    idempotency_key = models.CharField(max_length=255, null=True, blank=True, unique=True)
    dispatch_task_id = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    planned = models.BooleanField(default=False)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["mode"],
                condition=(
                    models.Q(finished_at__isnull=True)
                    & models.Q(mode__in=["all", "failed", "confirmed"])
                ),
                name="unique_active_global_link_check_run",
            ),
        ]


class LinkCheckQueueItem(models.Model):
    """Enlace pendiente de verificar: la fuente de verdad de la cola.

    Un contexto (URL general de una Platform o URL de una revista en una
    Platform) aparece como máximo una vez. Cada fila tiene un mensaje en
    RabbitMQ con su misma prioridad; si se sube la prioridad se publica otro y
    el anterior se descarta al llegar (su prioridad ya no coincide).
    """

    platform = models.ForeignKey(Platform, on_delete=models.CASCADE, related_name="+")
    journal_platform = models.ForeignKey(
        "journal.SharedJournalPlatform", on_delete=models.CASCADE,
        null=True, blank=True, related_name="+",
    )
    run = models.ForeignKey(LinkCheckRun, on_delete=models.CASCADE, related_name="queue_items")
    priority = models.PositiveSmallIntegerField()
    requested_at = models.DateTimeField(auto_now_add=True)
    claimed_at = models.DateTimeField(
        null=True, blank=True,
        help_text="Un worker lo está verificando desde este momento.",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["platform"],
                condition=models.Q(journal_platform__isnull=True),
                name="unique_queued_platform_link",
            ),
            models.UniqueConstraint(
                fields=["journal_platform"],
                condition=models.Q(journal_platform__isnull=False),
                name="unique_queued_journal_link",
            ),
        ]


class LinkCheckRequest(models.Model):
    """Durable mapping from an HTTP idempotency key to its logical run.

    More than one request key may legitimately join the same active run. The
    mapping therefore belongs in its own table instead of on ``LinkCheckRun``.
    Keys are scoped to the authenticated caller's request namespace.
    """

    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    idempotency_key = models.CharField(max_length=255)
    mode = models.CharField(max_length=10, choices=LinkCheckRun.Mode.choices)
    run = models.ForeignKey(LinkCheckRun, on_delete=models.PROTECT, related_name="requests")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["requested_by", "idempotency_key"],
                name="unique_link_check_request_key_per_user",
            ),
        ]


# ==============================================================================
# TABLAS INTERMEDIAS DE CLASIFICACIÓN (SharedPlatform*)
# ==============================================================================


class PlatformSectionOriginModel(AuditableModel):
    """Procedencia de un valor de sección dentro de una Platform."""

    is_manual = models.BooleanField(default=False)
    is_derived = models.BooleanField(default=False)

    class Meta:
        abstract = True

    def clean(self):
        super().clean()
        if not self.is_deleted and not (self.is_manual or self.is_derived):
            raise ValidationError(
                "Una relación de sección vigente debe tener una procedencia."
            )

    def save(self, *args, **kwargs):
        # Una relación creada directamente representa una selección manual;
        # los flujos derivados envían is_derived=True de forma explícita.
        if self._state.adding and not (self.is_manual or self.is_derived):
            self.is_manual = True
        return super().save(*args, **kwargs)

    def soft_delete(self, user=None, explanation=None):
        self.is_manual = False
        self.is_derived = False
        super().soft_delete(user=user, explanation=explanation)
        self.save(update_fields=["is_manual", "is_derived"])


class SharedPlatformSupport(PlatformSectionOriginModel):
    platform = models.ForeignKey(
        Platform,
        on_delete=models.PROTECT,
        related_name="support_links",
    )
    institution = models.ForeignKey(
        Institution,
        on_delete=models.PROTECT,
        related_name="platform_support_links",
    )

    class Meta:
        ordering = ["platform_id", "institution_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["platform", "institution"],
                name="unique_platform_institution",
            )
        ]

    def __str__(self):
        return f"{self.platform} <-> {self.institution}"


class SharedPlatformLanguage(PlatformSectionOriginModel):
    platform = models.ForeignKey(
        Platform,
        on_delete=models.PROTECT,
        related_name="language_links",
    )
    language = models.ForeignKey(
        Language,
        on_delete=models.PROTECT,
        related_name="platform_links",
    )

    class Meta:
        ordering = ["platform_id", "language_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["platform", "language"],
                name="unique_platform_language",
            )
        ]

    def __str__(self):
        return f"{self.platform} <-> {self.language}"


class SharedPlatformCountry(PlatformSectionOriginModel):
    platform = models.ForeignKey(
        Platform,
        on_delete=models.PROTECT,
        related_name="country_links",
    )
    country = models.ForeignKey(
        Country,
        on_delete=models.PROTECT,
        related_name="platform_links",
    )

    class Meta:
        ordering = ["platform_id", "country_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["platform", "country"],
                name="unique_platform_country",
            )
        ]

    def __str__(self):
        return f"{self.platform} <-> {self.country}"


class SharedPlatformKnowledgeArea(PlatformSectionOriginModel):
    platform = models.ForeignKey(
        Platform,
        on_delete=models.PROTECT,
        related_name="knowledge_area_links",
    )
    knowledge_area = models.ForeignKey(
        KnowledgeArea,
        on_delete=models.PROTECT,
        related_name="platform_links",
    )

    class Meta:
        ordering = ["platform_id", "knowledge_area_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["platform", "knowledge_area"],
                name="unique_platform_knowledge_area",
            )
        ]

    def __str__(self):
        return f"{self.platform} <-> {self.knowledge_area}"


class SharedPlatformMaterialType(PlatformSectionOriginModel):
    platform = models.ForeignKey(
        Platform,
        on_delete=models.PROTECT,
        related_name="material_type_links",
    )
    material_type = models.ForeignKey(
        MaterialType,
        on_delete=models.PROTECT,
        related_name="platform_links",
    )

    class Meta:
        ordering = ["platform_id", "material_type_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["platform", "material_type"],
                name="unique_platform_material_type",
            )
        ]

    def __str__(self):
        return f"{self.platform} <-> {self.material_type}"


class SharedPlatformAcademicProgram(PlatformSectionOriginModel):
    platform = models.ForeignKey(
        Platform,
        on_delete=models.PROTECT,
        related_name="academic_program_links",
    )
    academic_program = models.ForeignKey(
        AcademicProgram,
        on_delete=models.PROTECT,
        related_name="platform_links",
    )

    class Meta:
        ordering = ["platform_id", "academic_program_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["platform", "academic_program"],
                name="unique_platform_academic_program",
            )
        ]

    def __str__(self):
        return f"{self.platform} <-> {self.academic_program}"
