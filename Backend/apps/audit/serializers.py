from django.core.exceptions import FieldDoesNotExist, ValidationError
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from apps.account.models import SuperadminAuditEvent, User
from .models import AuditLog


def _display_relation_value(model, field_name, value, cache):
    if value in (None, ""):
        return value

    try:
        field = model._meta.get_field(field_name)
    except FieldDoesNotExist:
        if field_name.endswith("_id"):
            try:
                field = model._meta.get_field(field_name[:-3])
            except FieldDoesNotExist:
                return value
            if field.attname != field_name:
                return value
        else:
            return value

    if not (field.many_to_one or field.one_to_one):
        return value

    related_model = field.remote_field.model
    target_field = field.target_field
    cache_key = (related_model, target_field.name, str(value))
    if cache_key not in cache:
        try:
            related_object = related_model._base_manager.filter(
                **{target_field.name: value}
            ).first()
        except (TypeError, ValueError, ValidationError):
            related_object = None
        cache[cache_key] = str(related_object) if related_object is not None else value
    return cache[cache_key]


class AuditActorSerializer(serializers.ModelSerializer):
    """Información simplificada del usuario que realizó la acción."""

    class Meta:
        model = User
        fields = [
            "id",
            "code",
            "full_name",
            "email",
        ]
        read_only_fields = fields


class AuditLogListSerializer(serializers.ModelSerializer):
    """Serializa cambios con relaciones legibles y conserva su JSON original."""

    action_name = serializers.CharField(read_only=True)
    action_display = serializers.CharField(read_only=True)
    resource = serializers.CharField(read_only=True)
    resource_display = serializers.CharField(read_only=True)
    object_id = serializers.CharField(source="object_pk", read_only=True)
    actor_name = serializers.SerializerMethodField()
    changes = serializers.SerializerMethodField()
    changes_raw = serializers.JSONField(source="changes", read_only=True)
    is_soft_delete = serializers.BooleanField(read_only=True)
    is_restore = serializers.BooleanField(read_only=True)

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "timestamp",
            "action",
            "action_name",
            "action_display",
            "resource",
            "resource_display",
            "content_type",
            "object_id",
            "object_repr",
            "actor",
            "actor_name",
            "remote_addr",
            "is_soft_delete",
            "is_restore",
            "changes",
            "changes_raw",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.JSONField())
    def get_changes(self, obj):
        if not isinstance(obj.changes, dict):
            return obj.changes

        model = obj.content_type.model_class() if obj.content_type else None
        if model is None:
            return obj.changes

        cache = self.context.setdefault("_audit_relation_display_cache", {})
        return {
            field_name: [
                _display_relation_value(model, field_name, value, cache)
                for value in values
            ] if isinstance(values, list) else values
            for field_name, values in obj.changes.items()
        }

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_actor_name(self, obj):
        if obj.actor:
            return getattr(obj.actor, "full_name", str(obj.actor))
        return None


class AuditLogDetailSerializer(AuditLogListSerializer):
    """Serializador detallado para consultar un registro de auditoría individual."""

    actor_detail = AuditActorSerializer(source="actor", read_only=True)

    class Meta(AuditLogListSerializer.Meta):
        fields = AuditLogListSerializer.Meta.fields + [
            "actor_detail",
            "additional_data",
            "changes_text",
        ]
        read_only_fields = fields


class AuditResourceSerializer(serializers.Serializer):
    """Esquema descriptivo de un recurso / tabla auditada en el sistema."""

    resource = serializers.CharField()
    label = serializers.CharField()
    app = serializers.CharField()
    content_type_id = serializers.IntegerField()


class AuditActionSerializer(serializers.Serializer):
    """Esquema descriptivo de los tipos de acción auditables."""

    action = serializers.IntegerField()
    name = serializers.CharField()
    label = serializers.CharField()


class ArchivedAuditQuerySerializer(serializers.Serializer):
    """Período [start_date, end_date) en días UTC y página de la consulta archivada."""

    start_date = serializers.DateField()
    end_date = serializers.DateField()
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=10)

    def validate(self, attrs):
        if attrs["start_date"] >= attrs["end_date"]:
            raise serializers.ValidationError(
                {"end_date": "Debe ser posterior a start_date."}
            )
        return attrs


class SuperadminEventSerializer(serializers.ModelSerializer):
    """Evento de seguridad del superadmin tal como está en la base."""

    class Meta:
        model = SuperadminAuditEvent
        fields = [
            "id",
            "timestamp",
            "action",
            "actor",
            "actor_email",
            "target",
            "target_email",
            "details",
        ]
        read_only_fields = fields


class ArchivedSemesterSerializer(serializers.Serializer):
    """Semestre con registros archivados, listo para consultar con start_date/end_date."""

    label = serializers.CharField(help_text="Etiqueta del semestre, p. ej. 2026-I.")
    snapshot_id = serializers.CharField()
    start_date = serializers.DateField(help_text="Primer día (zona de la institución).")
    end_date = serializers.DateField(help_text="Día siguiente al último (fin exclusivo).")
    row_count = serializers.IntegerField(help_text="Registros archivados en el semestre.")


class ArchiveAnomalySerializer(serializers.Serializer):
    """Semestre ya comprimido con registros que esperan decisión."""

    source = serializers.CharField()
    snapshot_id = serializers.CharField()
    start = serializers.DateTimeField()
    end = serializers.DateTimeField()
    records = serializers.IntegerField()


class ResolveArchiveAnomalySerializer(serializers.Serializer):
    source = serializers.ChoiceField(choices=["auditlog", "superadmin_events"])
    snapshot_id = serializers.RegexField(r"^\d{8}T\d{6}Z_\d{8}T\d{6}Z$")
    action = serializers.ChoiceField(choices=["compress", "delete"])
    # Cantidad que el usuario vio: si cambió, no se ejecuta nada.
    expected_rows = serializers.IntegerField(min_value=1)


class ArchivedAuditPageSerializer(serializers.Serializer):
    """Respuesta paginada con el mismo formato que los demás listados."""

    current_page = serializers.IntegerField()
    total_pages = serializers.IntegerField()
    page_size = serializers.IntegerField()
    total_items = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = serializers.ListField(child=serializers.DictField())
