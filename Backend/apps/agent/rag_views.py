import uuid

from django.apps import apps
from django.core.exceptions import PermissionDenied as DomainPermissionDenied, ValidationError as DomainValidationError
from django.db import transaction
from django.db.models import OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema

from apps.core.pagination import CustomPageNumberPagination
from apps.account.session_security import make_private_no_store
from .rag_dependencies import DependencySnapshot, dependency_issues
from .rag_models import DEPENDENCY_MODELS, RagExample, RagRevision
from .rag_permissions import RagExamplePermission
from .rag_serializers import ProposalInput, ReviewInput
from .rag_services import approve_revision, propose_revision, review_example


class ReviewConflict(APIException):
    status_code = 409
    default_detail = "El ejemplo cambió durante la revisión. Actualice antes de decidir."


def person(user):
    return (user.full_name or user.email) if user else "Sistema"


def example_data(example):
    from .rag_retrieval import eligible_embeddings
    latest = example.revisions.order_by("-number").values("id", "number").first()
    return {
        "id": str(example.pk), "key": example.key, "status": example.status,
        "active_revision_id": example.active_revision_id,
        "latest_revision_id": latest["id"] if latest else None,
        "latest_revision_number": latest["number"] if latest else None,
        "embedding_ready": eligible_embeddings().filter(revision_id=example.active_revision_id).exists(),
        "review_reason": example.review_reason, "seed_source": example.seed_source,
        "created_by": person(example.created_by), "created_at": example.created_at, "updated_at": example.updated_at,
    }


def revision_data(revisions):
    revisions = list(revisions)
    issues = dependency_issues(revisions)
    rows = [dependency for revision in revisions for dependency in revision.dependencies.all()]
    snapshot = DependencySnapshot(((row.kind, row.object_id) for row in rows))
    result = []
    for revision in revisions:
        deps = []
        for dependency in revision.dependencies.all():
            obj = snapshot.objects.get((dependency.kind, dependency.object_id))
            # Los __str__ de las relaciones acceden a sus extremos; asignar los
            # objetos del lote para no consultar una vez por dependencia.
            if obj:
                for field in obj._meta.fields:
                    if field.is_relation:
                        kind = next((kind for kind, label in DEPENDENCY_MODELS.items()
                                     if label.lower() == field.remote_field.model._meta.label_lower), None)
                        parent = snapshot.objects.get((kind, getattr(obj, field.attname)))
                        if parent is not None:
                            field.set_cached_value(obj, parent)
            deps.append({"id": dependency.pk, "kind": dependency.kind, "object_id": dependency.object_id,
                         "source_key": dependency.source_key, "label": str(obj) if obj else "Referencia no resuelta",
                         "deleted": obj is None or obj.deleted_at is not None})
        result.append({
            "id": revision.pk, "number": revision.number, "stage": revision.stage, "scope": revision.scope,
            "language": revision.language, "user_message": revision.user_message, "context": revision.context,
            "expected_response": revision.expected_response, "guidance": revision.guidance,
            "review_status": revision.review_status, "proposed_by": person(revision.proposed_by),
            "approved_by": person(revision.approved_by) if revision.approved_by_id else None,
            "created_at": revision.created_at, "approved_at": revision.approved_at,
            "dependencies": deps, "validation_errors": issues.get(revision.pk, []),
        })
    return result


def detail(example):
    latest = example.revisions.order_by("-number").first()
    ids = {revision_id for revision_id in [example.active_revision_id, latest.pk if latest else None] if revision_id}
    revisions = revision_data(example.revisions.filter(pk__in=ids).select_related(
        "proposed_by", "approved_by").prefetch_related("dependencies").order_by("-number"))
    return {**example_data(example), "revisions": revisions}


def paginated(queryset, request, render):
    pagination = CustomPageNumberPagination()
    page = pagination.paginate_queryset(queryset, request)
    return pagination.get_paginated_response(render(page))


class RagAdminView(APIView):
    permission_classes = [RagExamplePermission]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        make_private_no_store(response)
        return response

    def handle_exception(self, exc):
        if isinstance(exc, DomainPermissionDenied):
            exc = PermissionDenied(str(exc))
        elif isinstance(exc, DomainValidationError):
            exc = ValidationError(getattr(exc, "message_dict", None) or exc.messages)
        return super().handle_exception(exc)


class RagExamplesView(RagAdminView):
    @extend_schema(tags=["Agente - Ejemplos"], responses=OpenApiTypes.OBJECT)
    def get(self, request):
        latest = RagRevision.objects.filter(example=OuterRef("pk")).order_by("-number")
        queryset = RagExample.objects.annotate(
            latest_revision_id=Subquery(latest.values("id")[:1]),
            latest_revision_number=Subquery(latest.values("number")[:1]),
            latest_stage=Subquery(latest.values("stage")[:1]),
            latest_message=Subquery(latest.values("user_message")[:1]),
            latest_review_status=Subquery(latest.values("review_status")[:1]),
        ).order_by("-updated_at", "pk")
        status = request.query_params.get("status")
        if status:
            if status not in RagExample.Status.values:
                raise ValidationError({"status": "Estado no válido."})
            queryset = queryset.filter(status=status)
        search = request.query_params.get("search", "").strip()[:200]
        if search:
            queryset = queryset.filter(Q(key__icontains=search) | Q(latest_message__icontains=search))
        return paginated(queryset, request, lambda rows: [{
            "id": str(row.pk), "key": row.key, "status": row.status, "updated_at": row.updated_at,
            "latest_revision_id": row.latest_revision_id, "latest_revision_number": row.latest_revision_number,
            "stage": row.latest_stage, "user_message": (row.latest_message or "")[:300],
            "pending_review": row.latest_review_status == "pending", "active_revision_id": row.active_revision_id,
        } for row in rows])

    @extend_schema(tags=["Agente - Ejemplos"], request=ProposalInput, responses={201: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = ProposalInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        content = dict(serializer.validated_data)
        dependencies = content.pop("dependencies")
        content.pop("expected_latest_revision", None)
        revision = propose_revision(actor=request.user, key="rag-" + uuid.uuid4().hex,
                                    content=content, dependencies=dependencies)
        return Response(detail(revision.example), status=201)


class RagExampleView(RagAdminView):
    @extend_schema(tags=["Agente - Ejemplos"], responses=OpenApiTypes.OBJECT)
    def get(self, request, example_id):
        return Response(detail(get_object_or_404(RagExample.objects.select_related("created_by"), pk=example_id)))


class RagRevisionsView(RagAdminView):
    @extend_schema(tags=["Agente - Ejemplos"], responses=OpenApiTypes.OBJECT)
    def get(self, request, example_id):
        example = get_object_or_404(RagExample, pk=example_id)
        queryset = example.revisions.select_related("proposed_by", "approved_by").prefetch_related("dependencies").order_by("-number")
        return paginated(queryset, request, revision_data)

    @transaction.atomic
    @extend_schema(tags=["Agente - Ejemplos"], request=ProposalInput, responses={201: OpenApiTypes.OBJECT})
    def post(self, request, example_id):
        serializer = ProposalInput(data=request.data, context={"existing": True})
        serializer.is_valid(raise_exception=True)
        content = dict(serializer.validated_data)
        example = get_object_or_404(RagExample.objects.select_for_update(), pk=example_id)
        if example.revisions.order_by("-number").values_list("pk", flat=True).first() != content.pop("expected_latest_revision"):
            raise ReviewConflict()
        dependencies = content.pop("dependencies")
        propose_revision(actor=request.user, example=example, content=content, dependencies=dependencies)
        return Response(detail(example), status=201)


class RagReviewView(RagAdminView):
    @transaction.atomic
    @extend_schema(tags=["Agente - Ejemplos"], request=ReviewInput, responses=OpenApiTypes.OBJECT)
    def post(self, request, example_id, action):
        serializer = ReviewInput(data=request.data, context={"action": action})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        example = get_object_or_404(RagExample.objects.select_for_update(), pk=example_id)
        latest = example.revisions.order_by("-number").first()
        if (example.status != data["expected_status"] or example.active_revision_id != data["expected_active_revision"]
                or (latest.pk if latest else None) != data["expected_latest_revision"]):
            raise ReviewConflict()
        revision = get_object_or_404(example.revisions, pk=data["revision_id"])
        if action == "approve":
            approve_revision(actor=request.user, revision=revision, reason=data.get("reason", ""))
        else:
            if revision.pk != (example.active_revision_id or (latest.pk if latest else None)):
                raise ReviewConflict("Seleccione la revisión vigente antes de decidir sobre el ejemplo.")
            review_example(actor=request.user, example=example, action={
                "confirm": "confirmed", "suspend": "suspended", "retire": "retired",
            }[action], reason=data["reason"])
        example.refresh_from_db()
        return Response(detail(example))


class RagHistoryView(RagAdminView):
    @extend_schema(tags=["Agente - Ejemplos"], responses=OpenApiTypes.OBJECT)
    def get(self, request, example_id):
        example = get_object_or_404(RagExample, pk=example_id)
        queryset = example.review_events.select_related("actor", "revision").order_by("-created_at", "-pk")
        return paginated(queryset, request, lambda rows: [{
            "id": row.pk, "action": row.action, "actor": person(row.actor), "created_at": row.created_at,
            "revision_number": row.revision.number, "reason": row.reason,
        } for row in rows])


class RagDependencyOptionsView(RagAdminView):
    @extend_schema(tags=["Agente - Ejemplos"], responses=OpenApiTypes.OBJECT)
    def get(self, request):
        kind = request.query_params.get("kind")
        if kind not in DEPENDENCY_MODELS:
            raise ValidationError({"kind": "Seleccione un tipo de dependencia válido."})
        model = apps.get_model(DEPENDENCY_MODELS[kind])
        parents = [field for field in model._meta.fields if field.is_relation
                   and field.remote_field.model._meta.app_label in {"catalog", "journal", "platforms"}]
        queryset = model.objects.select_related(*(field.name for field in parents)).order_by("pk")
        queryset = queryset.filter(**{field.name + "__deleted_at__isnull": True for field in parents})
        search = request.query_params.get("search", "").strip()[:200]
        if search:
            criteria = Q()
            for field in model._meta.fields:
                if field.name in {"name", "title", "issn", "abbreviation"}:
                    criteria |= Q(**{field.name + "__icontains": search})
            for field in parents:
                for related_field in field.remote_field.model._meta.fields:
                    if related_field.name in {"name", "title", "issn", "abbreviation"}:
                        criteria |= Q(**{field.name + "__" + related_field.name + "__icontains": search})
            queryset = queryset.filter(criteria)
        def render(rows):
            return [{"kind": kind, "object_id": row.pk, "label": str(row),
                     "publication_status": ("publicado" if row.active and row.validated_at else "pendiente")
                     if kind == "journal" else getattr(row, "status", None)} for row in rows]
        return paginated(queryset, request, render)
