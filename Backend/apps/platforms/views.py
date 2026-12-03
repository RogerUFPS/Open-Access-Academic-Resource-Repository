import logging

from django.db.models import F, Prefetch
from kombu.exceptions import OperationalError
from django.utils import timezone

from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    OpenApiTypes,
    extend_schema,
    extend_schema_view,
    inline_serializer,
)

from rest_framework import serializers as drf_serializers
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from apps.core.serializers import ImageUploadSerializer
from apps.core.viewsets import (
    AuditableViewSet,
    PublicReadCacheMixin,
    ResourceImageMixin,
    get_acting_user,
)
from apps.core.pagination import CustomPageNumberPagination
from apps.account.authentication import CookieSessionAuthentication
from apps.account.scheduler_authentication import SchedulerTokenAuthentication

from . import classification, filters, link_queue, link_runs, models, serializers, services
from .permissions import LinkVerificationPermission

logger = logging.getLogger(__name__)

IDEMPOTENCY_PARAMETER = OpenApiParameter(
    name="Idempotency-Key", type=OpenApiTypes.STR,
    location=OpenApiParameter.HEADER,
    description="Opcional, hasta 255 caracteres. Reutilizar al reintentar la misma operación.",
)
ENQUEUE_RESPONSES = {
    202: serializers.LinkCheckTriggerResponseSerializer,
    400: None, 401: None, 403: None, 409: None, 503: None,
}


def requested_by_scheduler(request) -> bool:
    """La llamada viene de Celery Beat (Bearer del scheduler), no de una persona."""
    return isinstance(
        getattr(request, "successful_authenticator", None), SchedulerTokenAuthentication,
    )


def enqueue_link_check(request, *, mode, priority, **scope):
    """Encola una verificación de enlaces y responde 202 con la ronda.

    Toda verificación es asíncrona (Backend/docs/MONITOREO_ENLACES.md §12):
    la respuesta no espera comprobaciones HTTP ni correo.
    """
    idempotency_key = request.headers.get("Idempotency-Key", "").strip() or None
    if idempotency_key and len(idempotency_key) > 255:
        return Response(
            {"detail": "Idempotency-Key no puede superar 255 caracteres."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        run = link_runs.request_run(
            mode=mode, user=get_acting_user(request), priority=priority,
            idempotency_key=idempotency_key, **scope,
        )
    except link_runs.IdempotencyConflict:
        return Response(
            {"detail": "Idempotency-Key ya fue usado para otra operación."},
            status=status.HTTP_409_CONFLICT,
        )
    try:
        run = link_runs.dispatch(run.pk)
    except OperationalError:
        logger.exception("No se pudo encolar ronda de enlaces: run=%s", run.pk)
        return Response(
            {"detail": "No se pudo confirmar el envío al broker.", "run_id": run.pk},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return Response(
        {
            "run_id": run.pk,
            "task_id": run.dispatch_task_id,
            "mode": run.mode,
            "priority": run.priority,
        },
        status=status.HTTP_202_ACCEPTED,
    )


def _with_public_link_logs(queryset):
    return queryset.prefetch_related(
        Prefetch(
            "link_check_logs",
            queryset=(
                models.LinkCheckLog.objects
                .filter(journal_platform__isnull=True)
                .order_by(*services.LINK_LOG_ORDERING)[:1]
            ),
            to_attr="_public_link_logs",
        )
    )


def _with_public_relations(queryset):
    relation_specs = (
        ("support_links", models.SharedPlatformSupport, "institution"),
        ("language_links", models.SharedPlatformLanguage, "language"),
        ("country_links", models.SharedPlatformCountry, "country"),
        ("knowledge_area_links", models.SharedPlatformKnowledgeArea, "knowledge_area"),
        ("material_type_links", models.SharedPlatformMaterialType, "material_type"),
        ("academic_program_links", models.SharedPlatformAcademicProgram, "academic_program"),
    )
    prefetches = []
    for relation_name, through_model, relation_field in relation_specs:
        related_lookup = f"{relation_field}__deleted_at__isnull"
        prefetches.append(
            Prefetch(
                relation_name,
                queryset=(
                    through_model.objects
                    .filter(**{related_lookup: True})
                    .select_related(relation_field)
                    .order_by(f"{relation_field}__name")
                ),
                to_attr=f"_public_{relation_name}",
            )
        )
    return queryset.select_related("valid_sintaxis").prefetch_related(*prefetches)


def _with_admin_relations(queryset):
    # Las reglas administrativas difieren de las públicas: conservar el filtro
    # del manager de los vínculos y la representación actual de procedencia.
    relation_specs = (
        ("support_links", "institutions", models.SharedPlatformSupport, "institution"),
        ("language_links", "languages", models.SharedPlatformLanguage, "language"),
        ("country_links", "countries", models.SharedPlatformCountry, "country"),
        ("knowledge_area_links", "knowledge_areas", models.SharedPlatformKnowledgeArea, "knowledge_area"),
        ("material_type_links", "material_types", models.SharedPlatformMaterialType, "material_type"),
        ("academic_program_links", "academic_programs", models.SharedPlatformAcademicProgram, "academic_program"),
    )
    return queryset.prefetch_related(*(
        Prefetch(
            relation_name,
            queryset=through_model.objects.select_related(relation_field).order_by(
                f"{relation_field}__name",
            ),
            to_attr=f"_admin_{data_field}",
        )
        for relation_name, data_field, through_model, relation_field in relation_specs
    ))


# ==============================================================================
# VALID SINTAXIS
# ==============================================================================

@extend_schema_view(
    list=extend_schema(
        summary="Listar sintaxis válidas",
        description=(
            "Obtiene el listado administrativo de sintaxis de búsqueda "
            "admitidas por las plataformas."
        ),
        tags=["Plataformas - Sintaxis"],
    ),
    retrieve=extend_schema(
        summary="Consultar sintaxis válida",
        description=(
            "Obtiene el detalle de una sintaxis de búsqueda válida."
        ),
        tags=["Plataformas - Sintaxis"],
    ),
    create=extend_schema(
        summary="Crear sintaxis válida",
        description=(
            "Registra una nueva sintaxis de búsqueda admitida."
        ),
        request=serializers.ValidSintaxisSerializer,
        responses={
            201: serializers.ValidSintaxisSerializer,
        },
        tags=["Plataformas - Sintaxis"],
    ),
    update=extend_schema(
        summary="Actualizar sintaxis válida",
        description=(
            "Actualiza completamente una sintaxis de búsqueda."
        ),
        request=serializers.ValidSintaxisSerializer,
        responses={
            200: serializers.ValidSintaxisSerializer,
        },
        tags=["Plataformas - Sintaxis"],
    ),
    partial_update=extend_schema(
        summary="Actualizar parcialmente sintaxis válida",
        description=(
            "Actualiza uno o varios campos de una sintaxis de búsqueda."
        ),
        request=serializers.ValidSintaxisSerializer,
        responses={
            200: serializers.ValidSintaxisSerializer,
        },
        tags=["Plataformas - Sintaxis"],
    ),
    destroy=extend_schema(
        summary="Eliminar sintaxis válida",
        description=(
            "Retira una sintaxis de búsqueda mediante eliminación lógica "
            "(Soft Delete)."
        ),
        responses={
            200: inline_serializer(
                name="ValidSintaxisSoftDeleteResponse",
                fields={
                    "detail": drf_serializers.CharField(),
                    "permanent": drf_serializers.BooleanField(),
                },
            ),
            204: None,
            400: inline_serializer(
                name="ValidSintaxisDeleteValidationError",
                fields={
                    "detail": drf_serializers.CharField(
                        required=False,
                    ),
                    "delete_explanation": drf_serializers.ListField(
                        child=drf_serializers.CharField(),
                        required=False,
                    ),
                },
            ),
        },
        tags=["Plataformas - Sintaxis"],
    ),
)
class ValidSintaxisViewSet(AuditableViewSet):
    """
    CRUD administrativo para la gestión de sintaxis de búsqueda admitidas.
    """

    queryset = models.ValidSintaxis.objects.all()
    serializer_class = serializers.ValidSintaxisSerializer

    search_fields = [
        "name",
    ]

    ordering_fields = [
        "name",
        "created_at",
    ]

    def destroy(self, request, *args, **kwargs):
        syntax = self.get_object()
        if syntax.platforms.filter(deleted_at__isnull=True).exists():
            return Response(
                {"detail": (
                    "No se puede eliminar el registro porque está siendo utilizado "
                    "por otros registros vigentes."
                )},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().destroy(request, *args, **kwargs)

    @extend_schema(
        summary="Buscar sintaxis vigentes similares",
        request=serializers.ValidSintaxisSimilarityRequestSerializer,
        responses={200: inline_serializer(
            name="ValidSintaxisSimilarityResponse",
            fields={
                "results": serializers.ValidSintaxisSimilarityResultSerializer(many=True),
            },
        )},
        tags=["Plataformas - Sintaxis"],
    )
    @action(detail=False, methods=["post"], url_path="similar")
    def similar(self, request):
        body = serializers.ValidSintaxisSimilarityRequestSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        return Response(
            {"results": services.similar_syntaxes(body.validated_data)},
            status=status.HTTP_200_OK,
        )


# ==============================================================================
# HISTORIAL DE VERIFICACIÓN DE ENLACES
# ==============================================================================

@extend_schema_view(
    list=extend_schema(
        summary="Listar verificaciones de enlaces",
        description=(
            "Obtiene el historial de verificaciones realizadas sobre "
            "los enlaces de las plataformas. Por defecto muestra primero "
            "las verificaciones más recientes y deja al final los registros "
            "todavía no verificados. Use journal_platform__isnull=true para "
            "consultar únicamente URLs públicas generales y "
            "verification_status=unverified|available|unavailable para "
            "distinguir su estado semántico. current=true limita a URLs vigentes. "
            "failure_confirmed=true devuelve solo URLs vigentes comprobadas, "
            "no disponibles y con al menos cinco fallos consecutivos. "
            "failure_confirmed=false devuelve su complemento dentro de URLs vigentes. "
            "failure_confirmed es solo un filtro: no es un campo de cada resultado. "
            "unavailable incluye fallos no confirmados y caídas confirmadas. "
            "El estado de correo failure_notified_at no condiciona la consulta. "
            "Requiere platforms.link-check-logs.view.\n\n"
            "Combinaciones recomendadas:\n"
            "- Todos los vigentes: current=true.\n"
            "- Todos los no disponibles: current=true&verification_status=unavailable.\n"
            "- Caídas confirmadas: current=true&failure_confirmed=true.\n"
            "- No disponibles sin confirmar: "
            "current=true&verification_status=unavailable&failure_confirmed=false.\n\n"
            "Un éxito genera un nuevo evento available con fail_count=0 y el contexto "
            "sale del conjunto confirmado; los fallos anteriores permanecen en el historial."
        ),
        parameters=[
            OpenApiParameter(
                name="current",
                type=OpenApiTypes.BOOL,
                location=OpenApiParameter.QUERY,
                description=(
                    "true: último evento no eliminado por contexto vigente "
                    "(created_at DESC, pk DESC), nunca por last_check. "
                    "false: logs que ya no pertenecen al conjunto vigente. "
                    "Omitido: sin restricción de vigencia, salvo la impuesta por otros filtros. "
                    "Los filtros failure_confirmed=true y false restringen a contextos vigentes."
                ),
            ),
            OpenApiParameter(
                name="verification_status",
                type=OpenApiTypes.STR,
                enum=["unverified", "available", "unavailable"],
                location=OpenApiParameter.QUERY,
                description=(
                    "unverified: last_check nulo. available: comprobado y disponible. "
                    "unavailable: comprobado y no disponible; incluye fallos no confirmados "
                    "y caídas confirmadas. No restringe por sí solo a URLs vigentes."
                ),
            ),
            OpenApiParameter(
                name="failure_confirmed",
                type=OpenApiTypes.BOOL,
                location=OpenApiParameter.QUERY,
                description=(
                    "Filtro, no atributo de LinkCheckLogSerializer. true: URL vigente "
                    "comprobada, no disponible y con cinco o más fallos consecutivos. "
                    "false: complemento dentro de URLs vigentes, incluidos disponibles "
                    "y sin verificar. Combinar false con verification_status=unavailable "
                    "para consultar solo fallos no confirmados. Omitido: no aplica este filtro. "
                    "Independiente del envío de correo y de failure_notified_at."
                ),
            ),
            OpenApiParameter(
                name="page_size",
                type=OpenApiTypes.INT,
                location=OpenApiParameter.QUERY,
                required=False,
                description=(
                    "Cantidad de registros por página. Valor predeterminado: "
                    "10; máximo permitido: 100."
                ),
            ),
        ],
        tags=["Plataformas - Verificación de enlaces"],
    ),
    retrieve=extend_schema(
        summary="Consultar verificación de enlace",
        description=(
            "Obtiene el detalle de una verificación de enlace."
        ),
        tags=["Plataformas - Verificación de enlaces"],
    ),
)
class LinkCheckLogViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Consulta de solo lectura del historial de verificaciones de enlaces.
    """

    queryset = models.LinkCheckLog.objects.order_by(
        F("last_check").desc(nulls_last=True),
        "-created_at",
        "-pk",
    )
    serializer_class = serializers.LinkCheckLogSerializer
    pagination_class = CustomPageNumberPagination

    filterset_class = filters.LinkCheckLogFilter

    ordering_fields = [
        "last_check",
        "fail_count",
        "created_at",
    ]

    @extend_schema(
        summary="Verificar enlaces seleccionados",
        description=(
            "Encola exactamente los enlaces indicados (IDs de LinkCheckLog vigentes) con "
            "prioridad 9 (manual específica). Los IDs de historial sustituido se ignoran. "
            "Un enlace que ya está en cola no se duplica: solo sube su prioridad. "
            "Exige platforms.platforms.check_link. Asíncrono: responde 202."
        ),
        request=serializers.LinkCheckSelectionSerializer,
        parameters=[IDEMPOTENCY_PARAMETER],
        responses=ENQUEUE_RESPONSES,
        tags=["Plataformas - Verificación de enlaces"],
    )
    @action(
        detail=False, methods=["post"], url_path="check",
        permission_classes=[LinkVerificationPermission],
    )
    def check(self, request):
        body = serializers.LinkCheckSelectionSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        return enqueue_link_check(
            request, mode=models.LinkCheckRun.Mode.LINKS,
            priority=link_queue.PRIORITY_SPECIFIC, link_ids=body.validated_data["ids"],
        )


# ==============================================================================
# PLATAFORMAS - ADMINISTRACIÓN
# ==============================================================================

@extend_schema_view(
    list=extend_schema(
        summary="Listar plataformas",
        description=(
            "Obtiene el listado administrativo de plataformas "
            "registradas en el sistema."
        ),
        tags=["Plataformas - Administración"],
    ),
    retrieve=extend_schema(
        summary="Consultar plataforma",
        description=(
            "Obtiene el detalle administrativo de una plataforma."
        ),
        tags=["Plataformas - Administración"],
    ),
    create=extend_schema(
        summary="Crear plataforma",
        description=(
            "Registra una nueva plataforma de información académica."
        ),
        request=serializers.PlatformSerializer,
        responses={
            201: serializers.PlatformSerializer,
        },
        tags=["Plataformas - Administración"],
    ),
    update=extend_schema(
        summary="Actualizar plataforma",
        description=(
            "Actualiza completamente la información de una plataforma."
            " Si la plataforma está PUBLICADO vuelve a BORRADOR y debe "
            "validarse y publicarse de nuevo."
        ),
        request=serializers.PlatformSerializer,
        responses={
            200: serializers.PlatformSerializer,
        },
        tags=["Plataformas - Administración"],
    ),
    partial_update=extend_schema(
        summary="Actualizar parcialmente una plataforma",
        description=(
            "Actualiza uno o varios campos de una plataforma."
            " Si la plataforma está PUBLICADO vuelve a BORRADOR y debe "
            "validarse y publicarse de nuevo."
        ),
        request=serializers.PlatformSerializer,
        responses={
            200: serializers.PlatformSerializer,
        },
        tags=["Plataformas - Administración"],
    ),
    destroy=extend_schema(
        summary="Eliminar plataforma",
        description=(
            "Retira una plataforma mediante eliminación lógica "
            "(Soft Delete). Si la plataforma tiene relaciones de negocio, "
            "debe enviarse una explicación de eliminación en el cuerpo "
            "de la solicitud."
        ),
        responses={
            200: inline_serializer(
                name="PlatformSoftDeleteResponse",
                fields={
                    "detail": drf_serializers.CharField(),
                    "permanent": drf_serializers.BooleanField(),
                },
            ),
            204: None,
            400: inline_serializer(
                name="PlatformDeleteValidationError",
                fields={
                    "detail": drf_serializers.CharField(
                        required=False,
                    ),
                    "delete_explanation": drf_serializers.ListField(
                        child=drf_serializers.CharField(),
                        required=False,
                    ),
                },
            ),
        },
        tags=["Plataformas - Administración"],
    ),
)
class PlatformViewSet(ResourceImageMixin, AuditableViewSet):
    """
    CRUD y ciclo de vida administrativo de plataformas.
    """

    queryset = _with_public_link_logs(models.Platform.objects.all())
    serializer_class = serializers.PlatformSerializer
    image_folder = "platforms"

    def image_changed(self, instance, request):
        """Cambiar la imagen es editar la ficha: PUBLICADO vuelve a BORRADOR."""
        serializers.PlatformSerializer._clear_validation(instance)

    def get_queryset(self):
        queryset = super().get_queryset()
        if getattr(self, "action", None) == "list":
            return _with_admin_relations(queryset)
        return queryset

    search_fields = [
        "name",
    ]

    filterset_class = filters.PlatformFilter

    ordering_fields = [
        "name",
        "status",
        "start_period",
        "finish_period",
        "created_at",
    ]

    def destroy(self, request, *args, **kwargs):
        platform = self.get_object()
        if platform.journal_links.filter(journal__deleted_at__isnull=True).exists():
            return Response(
                {"detail": (
                    "No se puede eliminar la plataforma porque tiene revistas "
                    "asociadas. Desvincule primero las revistas de la plataforma."
                )},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().destroy(request, *args, **kwargs)

    @extend_schema(
        summary="Publicar plataforma",
        description=(
            "Cambia el estado de una plataforma a PUBLICADO y registra "
            "la validación correspondiente. Una plataforma publicada "
            "puede estar disponible para la exploración pública."
        ),
        request=None,
        responses={
            200: serializers.PlatformSerializer,
        },
        tags=["Plataformas - Administración"],
    )
    @action(
        detail=True,
        methods=["post"],
        url_path="publish",
    )
    def publish(self, request, pk=None):
        instance = self.get_object()
        user = get_acting_user(request)

        updated_platform = services.publish_platform(
            platform=instance,
            user=user,
        )

        return Response(
            self.get_serializer(updated_platform).data,
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        summary="Marcar plataforma como obsoleta",
        description=(
            "Cambia el estado de una plataforma a OBSOLETO. "
            "La plataforma deja de considerarse publicada y el sistema "
            "registra automáticamente su fecha de obsolescencia."
        ),
        request=None,
        responses={
            200: serializers.PlatformSerializer,
        },
        tags=["Plataformas - Administración"],
    )
    @action(
        detail=True,
        methods=["post"],
        url_path="mark-obsolete",
    )
    def mark_obsolete(self, request, pk=None):
        instance = self.get_object()
        user = get_acting_user(request)

        updated_platform = services.mark_platform_obsolete(
            platform=instance,
            user=user,
        )

        return Response(
            self.get_serializer(updated_platform).data,
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        summary="Reactivar plataforma",
        description=(
            "Reactiva una plataforma previamente marcada como obsoleta "
            "y la devuelve al estado BORRADOR para una nueva validación. "
            "La fecha de obsolescencia se limpia automáticamente."
        ),
        request=None,
        responses={
            200: serializers.PlatformSerializer,
        },
        tags=["Plataformas - Administración"],
    )
    @action(
        detail=True,
        methods=["post"],
        url_path="reactivate",
    )
    def reactivate(self, request, pk=None):
        instance = self.get_object()
        user = get_acting_user(request)

        updated_platform = services.reactivate_platform(
            platform=instance,
            user=user,
        )

        return Response(
            self.get_serializer(updated_platform).data,
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        summary="Administrar imagen de plataforma",
        description=(
            "``POST`` sube una imagen JPEG, PNG, GIF o WebP a RustFS y la "
            "asigna a ``url_image``; la imagen es opcional y la respuesta "
            "incluye una URL pública permanente, sin expiración. "
            "``DELETE`` quita la imagen. Si fue subida por este backend, "
            "también se elimina de RustFS; las URLs externas solo se "
            "desasocian."
            " Una plataforma PUBLICADO vuelve a BORRADOR."
        ),
        request=ImageUploadSerializer,
        responses={
            200: serializers.PlatformSerializer,
            400: None,
            503: None,
        },
        tags=["Plataformas - Administración"],
    )
    @action(
        detail=True,
        methods=["post", "delete"],
        url_path="image",
        parser_classes=[MultiPartParser, FormParser],
    )
    def image(self, request, pk=None):
        if request.method == "DELETE":
            return self._delete_resource_image(request)
        return self._upload_resource_image(request)

    @extend_schema(
        summary="Verificar la URL pública de una plataforma",
        description=(
            "Encola la verificación de la URL pública vigente con prioridad 9 (manual "
            "específica). Si se envía `url`, primero se registra como URL vigente "
            "(sin verificar). Asíncrono: responde 202 y el resultado aparece en el "
            "historial al terminar. Manual y automático comparten el contador."
        ),
        request=inline_serializer(
            name="PlatformLinkCheckRequest",
            fields={
                "url": drf_serializers.URLField(
                    required=False,
                    allow_null=True,
                    help_text=(
                        "URL pública de la plataforma. Si se omite, "
                        "se utiliza la última URL registrada."
                    ),
                ),
            },
        ),
        parameters=[IDEMPOTENCY_PARAMETER],
        responses=ENQUEUE_RESPONSES,
        tags=["Plataformas - Verificación de enlaces"],
    )
    @action(
        detail=True,
        methods=["post"],
        url_path="check-link",
    )
    def check_link(self, request, pk=None):
        url = request.data.get("url")
        if url is not None and not isinstance(url, str):
            return Response(
                {"url": "La URL debe ser una cadena de texto."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        current = services.prepare_platform_link_check(
            platform=self.get_object(),
            user=get_acting_user(request),
            url=url,
        )
        return enqueue_link_check(
            request, mode=models.LinkCheckRun.Mode.LINKS,
            priority=link_queue.PRIORITY_SPECIFIC, link_ids=[current.pk],
        )

    @extend_schema(
        summary="Verificar todos los enlaces de una plataforma",
        operation_id="platform_check_links",
        description=(
            "Encola la URL general y las URLs de todas las revistas vigentes de la "
            "plataforma con prioridad 5 (manual masiva). Asíncrono: responde 202. "
            "Exige que el último chequeo de la URL general esté disponible; si está "
            "sin verificar o no disponible responde 409 "
            "(code=platform_link_not_available) sin encolar ni volver a verificar."
        ),
        request=None,
        parameters=[IDEMPOTENCY_PARAMETER],
        responses={
            **ENQUEUE_RESPONSES,
            409: OpenApiResponse(description="URL general sin verificar o no disponible."),
        },
        tags=["Plataformas - Verificación de enlaces"],
    )
    @action(
        detail=True, methods=["post"], url_path="check-links",
        permission_classes=[LinkVerificationPermission],
    )
    def check_links(self, request, pk=None):
        platform = self.get_object()
        # Sin URL general disponible ninguna asociación sirve: verificar sus
        # revistas solo cargaría la cola. Se usa el último chequeo, sin repetirlo.
        if not services.link_is_serving(services.latest_platform_link_log(platform)):
            return Response(
                {
                    "detail": (
                        "La URL pública de la plataforma no está verificada como "
                        "disponible. Verifícala primero."
                    ),
                    "code": "platform_link_not_available",
                },
                status=status.HTTP_409_CONFLICT,
            )
        return enqueue_link_check(
            request, mode=models.LinkCheckRun.Mode.PLATFORM,
            priority=link_queue.PRIORITY_BULK, platform=platform,
        )

    def _global_priority(self, request):
        return (
            link_queue.PRIORITY_AUTOMATIC if requested_by_scheduler(request)
            else link_queue.PRIORITY_BULK
        )

    @extend_schema(
        summary="Encolar verificación total de enlaces vigentes",
        description=(
            "Asíncrono. Celery Beat la lanza cada 4 horas con prioridad 1; desde el panel "
            "sale con prioridad 5. Admite Bearer del scheduler o sesión con CSRF; exige "
            "platforms.platforms.check_link. Reutiliza la ronda activa (y le sube la "
            "prioridad si se pide con más). Un 202 siempre incluye task_id."
        ),
        request=None,
        parameters=[IDEMPOTENCY_PARAMETER],
        responses=ENQUEUE_RESPONSES,
        tags=["Plataformas - Verificación de enlaces"],
    )
    @action(
        detail=False, methods=["post"], url_path="check-links-async",
        permission_classes=[LinkVerificationPermission],
        authentication_classes=[
            SchedulerTokenAuthentication,
            CookieSessionAuthentication,
        ],
    )
    def check_all_links_async(self, request):
        return enqueue_link_check(
            request, mode=models.LinkCheckRun.Mode.ALL, priority=self._global_priority(request),
        )

    @extend_schema(
        summary="Encolar reintentos de enlaces con 1–4 fallos consecutivos",
        description=(
            "Asíncrono. Celery Beat la lanza cada 15 minutos con prioridad 1; desde el "
            "panel sale con prioridad 5. Solo URLs vigentes no disponibles con 1–4 "
            "fallos; desde el quinto fallo pasan a la ronda total y a check-confirmed-links."
        ),
        request=None,
        parameters=[IDEMPOTENCY_PARAMETER],
        responses=ENQUEUE_RESPONSES,
        tags=["Plataformas - Verificación de enlaces"],
    )
    @action(
        detail=False, methods=["post"], url_path="check-failed-links",
        permission_classes=[LinkVerificationPermission],
        authentication_classes=[
            SchedulerTokenAuthentication,
            CookieSessionAuthentication,
        ],
    )
    def check_failed_links(self, request):
        return enqueue_link_check(
            request, mode=models.LinkCheckRun.Mode.FAILED, priority=self._global_priority(request),
        )

    @extend_schema(
        summary="Reverificar las caídas confirmadas",
        description=(
            "Encola solo las URLs vigentes con caída confirmada (5 o más fallos "
            "consecutivos) con prioridad 5. Sirve para comprobar si se recuperaron sin "
            "esperar la ronda de 4 horas. Asíncrono: responde 202."
        ),
        request=None,
        parameters=[IDEMPOTENCY_PARAMETER],
        responses=ENQUEUE_RESPONSES,
        tags=["Plataformas - Verificación de enlaces"],
    )
    @action(
        detail=False, methods=["post"], url_path="check-confirmed-links",
        permission_classes=[LinkVerificationPermission],
    )
    def check_confirmed_links(self, request):
        return enqueue_link_check(
            request, mode=models.LinkCheckRun.Mode.CONFIRMED,
            priority=link_queue.PRIORITY_BULK,
        )

    @extend_schema(
        summary="Restaurar plataforma eliminada",
        description=(
            "Restaura una plataforma eliminada mediante Soft Delete. "
            "La plataforma restaurada regresa al estado BORRADOR, "
            "pierde su validación previa y debe ser publicada nuevamente."
        ),
        request=None,
        responses={
            200: serializers.PlatformSerializer,
            404: None,
        },
        tags=["Plataformas - Administración"],
    )
    @action(
        detail=True,
        methods=["post"],
        url_path="restore",
    )
    def restore(self, request, pk=None):
        model = self.queryset.model

        try:
            instance = model.all_objects.get(
                pk=pk,
                deleted_at__isnull=False,
            )
        except (model.DoesNotExist, ValueError):
            return Response(
                {
                    "detail": (
                        "No existe un registro eliminado con ese id."
                    )
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        acting_user = get_acting_user(request)

        instance.restore()

        # Regla de negocio:
        # una plataforma restaurada regresa a borrador
        # y requiere nueva validación.
        instance.status = models.Platform.Status.BORRADOR
        instance.validated_by = None
        instance.validated_at = None
        instance.updated_by = acting_user
        instance.updated_at = timezone.now()

        instance.save(
            update_fields=[
                "status",
                "validated_by",
                "validated_at",
                "updated_by",
                "updated_at",
            ]
        )
        classification.recalculate_platforms([instance.pk], user=acting_user)

        return Response(
            self.get_serializer(instance).data,
            status=status.HTTP_200_OK,
        )


# ==============================================================================
# PLATAFORMAS - PÚBLICO
# ==============================================================================

@extend_schema_view(
    list=extend_schema(
        summary="Explorar plataformas publicadas",
        description=(
            "Lista únicamente plataformas publicadas y no eliminadas."
        ),
        tags=["Plataformas - Público"],
    ),
    retrieve=extend_schema(
        summary="Consultar plataforma publicada",
        description=(
            "Obtiene la ficha pública de una plataforma publicada "
            "y no eliminada."
        ),
        tags=["Plataformas - Público"],
    ),
)
class PlatformPublicViewSet(
    PublicReadCacheMixin,
    viewsets.ReadOnlyModelViewSet,
):
    """
    Exploración pública de plataformas publicadas y no eliminadas.
    """

    queryset = _with_public_relations(_with_public_link_logs(
        models.Platform.objects.filter(
            status=models.Platform.Status.PUBLICADO,
        ).distinct()
    ))

    serializer_class = serializers.PlatformPublicSerializer

    filterset_class = filters.PlatformPublicFilter

    search_fields = [
        "name",
    ]

    ordering_fields = [
        "name",
        "start_period",
        "finish_period",
    ]
