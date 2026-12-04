"""Contratos administrativos; nunca aceptan autoría ni aprobación del cliente."""
from rest_framework import serializers

from .rag_models import DEPENDENCY_MODELS, RagExample, RagRevision


class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if isinstance(data, dict) and set(data) - set(self.fields):
            raise serializers.ValidationError({"non_field_errors": ["La solicitud contiene campos no permitidos."]})
        return super().to_internal_value(data)


class DependencyInput(StrictSerializer):
    kind = serializers.ChoiceField(choices=list(DEPENDENCY_MODELS))
    object_id = serializers.IntegerField(min_value=1, allow_null=True)
    source_key = serializers.CharField(max_length=500, required=False, allow_blank=True)

    def validate(self, attrs):
        if attrs["object_id"] is None and not attrs.get("source_key"):
            raise serializers.ValidationError("Una referencia no resuelta requiere su clave de origen.")
        return attrs


class ProposalInput(StrictSerializer):
    stage = serializers.ChoiceField(choices=RagRevision.Stage.choices)
    scope = serializers.ChoiceField(choices=RagRevision.Scope.choices)
    language = serializers.ChoiceField(choices=["es", "en", "pt"])
    user_message = serializers.CharField(max_length=8000)
    context = serializers.JSONField(default=dict)
    expected_response = serializers.JSONField()
    guidance = serializers.CharField(max_length=12000)
    dependencies = DependencyInput(many=True, max_length=100, default=list)
    expected_latest_revision = serializers.IntegerField(min_value=1, required=False)

    def validate(self, attrs):
        for field in ("context", "expected_response"):
            if not isinstance(attrs[field], dict):
                raise serializers.ValidationError({field: "Debe ser un objeto."})
        if not attrs["expected_response"]:
            raise serializers.ValidationError({"expected_response": "La respuesta no puede estar vacía."})
        if attrs["scope"] == "general" and attrs["dependencies"]:
            raise serializers.ValidationError({"dependencies": "Una guía general no admite dependencias editoriales."})
        if attrs["scope"] == "catalog" and not attrs["dependencies"]:
            raise serializers.ValidationError({"dependencies": "Seleccione dependencias del catálogo."})
        if self.context.get("existing") and "expected_latest_revision" not in attrs:
            raise serializers.ValidationError({"expected_latest_revision": "Vuelva a cargar la versión antes de proponer."})
        return attrs


class ReviewInput(StrictSerializer):
    revision_id = serializers.IntegerField(min_value=1)
    expected_latest_revision = serializers.IntegerField(min_value=1)
    expected_active_revision = serializers.IntegerField(min_value=1, allow_null=True)
    expected_status = serializers.ChoiceField(choices=RagExample.Status.choices)
    reason = serializers.CharField(max_length=2000, required=False, allow_blank=True)

    def validate(self, attrs):
        if self.context.get("action") != "approve" and not attrs.get("reason", "").strip():
            raise serializers.ValidationError({"reason": "Explique el motivo de la decisión."})
        return attrs
