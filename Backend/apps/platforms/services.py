import ipaddress
import socket
import time
from typing import NamedTuple, cast
from urllib.parse import urlsplit

import httpx
from django.db import transaction
from django.db.models import F, OuterRef, Q, Subquery
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from . import models


# Un servidor vivo completa la conexión (TCP + TLS) en 1-2 s: más de 10 s
# indica que está caído o bloquea. Ya conectado, se esperan hasta 30 s el
# primer byte de la respuesta (OJS lentos). Solo se leen las cabeceras.
LINK_CHECK_CONNECT_TIMEOUT_SECONDS = 10.0
LINK_CHECK_RESPONSE_TIMEOUT_SECONDS = 30.0
# Un único reintento ante errores de red o timeouts, tras una pausa corta.
LINK_CHECK_RETRY_DELAY_SECONDS = 2.0
LINK_CHECK_USER_AGENT = "RABD-LinkChecker/1.0"
LINK_FAILURE_THRESHOLD = 5
SYNTAX_SIMILARITY_LIMIT = 5
SYNTAX_SIMILARITY_THRESHOLD = 70

# Estos códigos indican que el servidor/recurso existe,
# aunque requiera autenticación o restrinja el acceso.
LINK_ACTIVE_AUTH_STATUSES = {401, 403}
# El contexto vigente es siempre el evento más reciente. No se ordena por
# last_check porque NULL representa "sin verificar", no menor antigüedad.
LINK_LOG_ORDERING = ("-created_at", "-pk")
BLOCKED_METADATA_HOSTS = {
    "instance-data.ec2.internal",
    "metadata.azure.internal",
    "metadata.google.internal",
}


def _normalize_syntax_value(value):
    if isinstance(value, str):
        return " ".join(value.split())
    if isinstance(value, dict):
        return {key: _normalize_syntax_value(value[key]) for key in sorted(value)}
    if isinstance(value, list):
        return [_normalize_syntax_value(item) for item in value]
    return value


def normalized_syntax_configuration(data: dict) -> dict:
    return _normalize_syntax_value({
        "booleans": data.get("booleans", []),
        "parenthesis": data.get("parenthesis", False),
        "fields": data.get("fields", {}),
    })


def syntax_comparison(candidate: dict, existing: dict) -> dict:
    candidate = normalized_syntax_configuration(candidate)
    existing = normalized_syntax_configuration(existing)
    comparable = ["booleans", "parenthesis"]
    comparable.extend(
        f"fields.{key}"
        for key in sorted(set(candidate["fields"]) | set(existing["fields"]))
        if candidate["fields"].get(key) or existing["fields"].get(key)
    )
    matching = []
    different = []
    for field in comparable:
        if field.startswith("fields."):
            key = field.split(".", 1)[1]
            left = candidate["fields"].get(key)
            right = existing["fields"].get(key)
        else:
            left, right = candidate[field], existing[field]
        (matching if left == right else different).append(field)
    similarity = round((len(matching) / len(comparable)) * 100) if comparable else 0
    return {
        "similarity": similarity,
        "matching_fields": matching,
        "different_fields": different,
    }


def find_identical_syntax(configuration: dict, *, exclude_id=None):
    queryset = models.ValidSintaxis.objects.all()
    if exclude_id is not None:
        queryset = queryset.exclude(pk=exclude_id)
    for syntax in queryset:
        if syntax_comparison(configuration, {
            "booleans": syntax.booleans,
            "parenthesis": syntax.parenthesis,
            "fields": syntax.fields,
        })["similarity"] == 100:
            return syntax
    return None


def similar_syntaxes(configuration: dict) -> list[dict]:
    results = []
    for syntax in models.ValidSintaxis.objects.all():
        comparison = syntax_comparison(configuration, {
            "booleans": syntax.booleans,
            "parenthesis": syntax.parenthesis,
            "fields": syntax.fields,
        })
        if comparison["similarity"] >= SYNTAX_SIMILARITY_THRESHOLD:
            results.append({"id": syntax.pk, "name": syntax.name, **comparison})
    return sorted(results, key=lambda item: (-item["similarity"], item["id"]))[
        :SYNTAX_SIMILARITY_LIMIT
    ]


def latest_platform_link_log(platform):
    """Retorna el último log no eliminado de la URL general."""
    prefetched = getattr(platform, "_public_link_logs", None)
    if prefetched is not None:
        return prefetched[0] if prefetched else None

    return (
        models.LinkCheckLog.objects
        .filter(platform=platform, journal_platform__isnull=True)
        .order_by(*LINK_LOG_ORDERING)
        .first()
    )


def latest_journal_link_log(journal_platform):
    """Retorna el último log no eliminado de una revista-plataforma."""
    prefetched = getattr(journal_platform, "_journal_link_logs", None)
    if prefetched is not None:
        return prefetched[0] if prefetched else None

    return (
        models.LinkCheckLog.objects
        .filter(journal_platform=journal_platform)
        .order_by(*LINK_LOG_ORDERING)
        .first()
    )


def link_verification_status(link_log) -> str:
    if link_log.last_check is None:
        return "unverified"
    return "available" if link_log.is_active else "unavailable"


def link_is_serving(link_log) -> bool:
    """URL vigente verificada y disponible (``available``)."""
    return (
        link_log is not None
        and link_log.last_check is not None
        and link_log.is_active
    )


def journal_platform_is_serving(journal_platform) -> bool:
    """Una asociación Journal–Platform es publicable y visible si la
    plataforma está publicada y tanto su URL pública como la URL de la
    revista en esa plataforma están verificadas y disponibles.

    Reutiliza los logs precargados (``_public_link_logs`` /
    ``_journal_link_logs``) cuando existen.
    """
    platform = journal_platform.platform
    return (
        platform.status == models.Platform.Status.PUBLICADO
        and link_is_serving(latest_platform_link_log(platform))
        and link_is_serving(latest_journal_link_log(journal_platform))
    )


def serving_link_logs():
    """Logs vigentes verificados y disponibles (mismo criterio en SQL)."""
    return current_link_logs().filter(last_check__isnull=False, is_active=True)


@transaction.atomic
def register_link_url(
    *,
    platform: models.Platform,
    url: str,
    user,
    journal_platform=None,
) -> models.LinkCheckLog:
    """
    Registra una URL nueva sin sobrescribir el historial.

    Si la URL coincide con la vigente para el mismo contexto, reutiliza
    el log actual y evita crear un registro redundante.
    """
    validate_safe_http_url(url)
    # El contexto estable es Platform: también se bloquea al persistir checks.
    models.Platform.objects.select_for_update().get(pk=platform.pk)

    if journal_platform is None:
        latest_log = (
            models.LinkCheckLog.objects
            .filter(platform=platform, journal_platform__isnull=True)
            .order_by(*LINK_LOG_ORDERING)
            .first()
        )
    else:
        if journal_platform.deleted_at is not None:
            raise ValidationError({
                "journal_url": (
                    "No se puede registrar una URL para una relación "
                    "revista-plataforma archivada."
                )
            })
        if journal_platform.platform_id != platform.pk:
            raise ValidationError({
                "journal_platform": (
                    "La relación revista-plataforma debe pertenecer a la "
                    "misma plataforma del enlace."
                )
            })
        latest_log = (
            models.LinkCheckLog.objects
            .filter(journal_platform=journal_platform)
            .order_by(*LINK_LOG_ORDERING)
            .first()
        )

    if latest_log is not None and latest_log.url == url:
        return latest_log

    link_log = models.LinkCheckLog.objects.create(
        platform=platform,
        journal_platform=journal_platform,
        url=url,
        is_active=False,
        last_check=None,
        created_by=user,
    )
    if hasattr(platform, "_public_link_logs"):
        delattr(platform, "_public_link_logs")
    if (
        journal_platform is not None
        and hasattr(journal_platform, "_journal_link_logs")
    ):
        delattr(journal_platform, "_journal_link_logs")
    return link_log


REQUIRED_PLATFORM_RELATIONS = (
    (
        "institutions",
        models.SharedPlatformSupport,
        "institution",
        "una institución responsable activa asociada",
    ),
    (
        "countries",
        models.SharedPlatformCountry,
        "country",
        "un país activo asociado",
    ),
    (
        "material_types",
        models.SharedPlatformMaterialType,
        "material_type",
        "un tipo de material activo asociado",
    ),
    (
        "languages",
        models.SharedPlatformLanguage,
        "language",
        "un idioma activo asociado",
    ),
)


def validate_platform_for_publication(
    platform: models.Platform,
    *,
    require_draft: bool = True,
) -> None:
    """
    Valida que la plataforma pueda pasar de borrador a publicado.
    """

    errors = {}

    if platform.is_deleted:
        errors["detail"] = (
            "No se puede publicar una plataforma que se encuentra eliminada."
        )

    if require_draft and platform.status != models.Platform.Status.BORRADOR:
        errors["status"] = (
            "Solo una plataforma en borrador puede publicarse."
        )

    if not platform.name or not platform.name.strip():
        errors["name"] = (
            "La plataforma debe tener un nombre."
        )

    if not platform.url_image or not platform.url_image.strip():
        errors["url_image"] = (
            "La plataforma debe tener una URL de imagen antes de publicarse."
        )

    # La URL pública es independiente de base_api_url. La URL vigente debe
    # tener una comprobación exitosa antes de publicar.
    current_link = latest_platform_link_log(platform)
    if current_link is None:
        errors["url"] = (
            "La plataforma debe tener una URL pública registrada "
            "en el historial de verificación de enlaces."
        )
    elif current_link.last_check is None:
        errors["url"] = (
            "La URL pública debe verificarse antes de publicar la plataforma."
        )
    elif not current_link.is_active:
        errors["url"] = (
            "La URL pública no se encuentra disponible. Corríjala o "
            "verifíquela nuevamente antes de publicar."
        )

    # Una API Key solamente tiene sentido si existe una API base.
    if platform.encrypted_api_key:
        if not platform.base_api_url or not platform.base_api_url.strip():
            errors["base_api_url"] = (
                "La plataforma debe tener una URL de API "
                "si tiene una API Key configurada."
            )

    if platform.is_harvestable and not platform.base_api_url:
        errors["base_api_url"] = (
            "Una plataforma cosechable debe tener una URL base de API."
        )

    if not platform.is_harvestable and (
        platform.base_api_url or platform.encrypted_api_key
    ):
        errors["is_harvestable"] = (
            "Una plataforma no cosechable no puede conservar "
            "configuración técnica de cosecha."
        )

    # Si no tiene API Key, base_api_url es completamente opcional.

    if not platform.start_period:
        errors["start_period"] = (
            "La plataforma debe tener una fecha de registro administrada "
            "por el sistema."
        )

    if (
        platform.start_period
        and platform.finish_period
        and platform.finish_period < platform.start_period
    ):
        errors["finish_period"] = (
            "La fecha de obsolescencia no puede ser anterior "
            "a la fecha de registro."
        )

    if not platform.valid_sintaxis_id:
        errors["valid_sintaxis"] = (
            "La plataforma debe tener una sintaxis de búsqueda asociada."
        )

    elif not models.ValidSintaxis.objects.filter(
        pk=platform.valid_sintaxis_id,
    ).exists():
        errors["valid_sintaxis"] = (
            "La sintaxis de búsqueda asociada no se encuentra activa."
        )

    for (
        field_name,
        through_model,
        relation_field,
        label,
    ) in REQUIRED_PLATFORM_RELATIONS:

        has_active_relation = through_model.objects.filter(
            platform=platform,
            is_manual=True,
            **{
                f"{relation_field}__deleted_at__isnull": True,
            },
        ).exists() or through_model.objects.filter(
            platform=platform,
            is_derived=True,
            **{f"{relation_field}__deleted_at__isnull": True},
        ).exists()

        if not has_active_relation:
            errors[field_name] = (
                f"La plataforma debe tener al menos {label}."
            )

    if errors:
        raise ValidationError(errors)


def validate_platform_for_obsolete(
    platform: models.Platform,
) -> None:
    """
    Valida que una plataforma pueda pasar de publicado a obsoleto.
    """

    errors = {}

    if platform.is_deleted:
        errors["detail"] = (
            "No se puede modificar una plataforma que se encuentra eliminada."
        )

    if platform.status != models.Platform.Status.PUBLICADO:
        errors["status"] = (
            "Solo una plataforma publicada puede marcarse como obsoleta."
        )

    if errors:
        raise ValidationError(errors)


def validate_platform_for_reactivation(
    platform: models.Platform,
) -> None:
    """
    Valida que una plataforma pueda regresar de obsoleto a borrador.
    """

    errors = {}

    if platform.is_deleted:
        errors["detail"] = (
            "No se puede reactivar una plataforma que se encuentra eliminada."
        )

    if platform.status != models.Platform.Status.OBSOLETO:
        errors["status"] = (
            "Solo una plataforma obsoleta puede regresar a borrador."
        )

    if errors:
        raise ValidationError(errors)


def _is_successful_link_status(
    status_code: int,
) -> bool:
    """
    Determina si un código HTTP representa un enlace disponible.

    Se consideran disponibles:
    - 2xx: respuesta exitosa.
    - 3xx: recurso existente con redirección.
    - 401: recurso existente que requiere autenticación.
    - 403: recurso existente con acceso restringido.
    """

    return (
        200 <= status_code < 400
        or status_code in LINK_ACTIVE_AUTH_STATUSES
    )


def _is_public_ip_address(
    raw_address: str,
) -> bool:
    """
    Determina si una dirección IP es públicamente enrutable.

    Se utiliza como protección para evitar que la verificación
    de enlaces consulte recursos internos del servidor.
    """

    try:
        address = ipaddress.ip_address(
            raw_address.split("%", 1)[0]
        )
    except ValueError:
        return False

    return (
        address.is_global
        and not address.is_multicast
        and not address.is_unspecified
    )


def validate_safe_http_url(
    url: str,
    *,
    field_name: str = "url",
) -> None:
    """
    Valida que una URL pueda consultarse de forma segura.

    Solo admite HTTP/HTTPS y bloquea destinos locales,
    privados, reservados o no públicamente enrutables.
    """

    try:
        parsed_url = urlsplit(url)
        port = parsed_url.port
    except ValueError:
        raise ValidationError({
            field_name: (
                "La URL configurada no es válida."
            )
        })

    if parsed_url.scheme.lower() not in {"http", "https"}:
        raise ValidationError({
            field_name: (
                "La URL debe utilizar el protocolo HTTP o HTTPS."
            )
        })

    hostname = parsed_url.hostname

    if not hostname:
        raise ValidationError({
            field_name: (
                "La URL debe contener un nombre de host válido."
            )
        })

    if parsed_url.username or parsed_url.password:
        raise ValidationError({
            field_name: (
                "La URL no puede contener credenciales embebidas."
            )
        })

    hostname = hostname.rstrip(".").lower()

    if (
        hostname == "localhost"
        or hostname.endswith(".localhost")
        or hostname.endswith(".local")
        or hostname in BLOCKED_METADATA_HOSTS
    ):
        raise ValidationError({
            field_name: (
                "La URL no puede apuntar a un recurso local."
            )
        })

    try:
        direct_ip = ipaddress.ip_address(hostname)
    except ValueError:
        direct_ip = None

    if direct_ip is not None:
        if not _is_public_ip_address(hostname):
            raise ValidationError({
                field_name: (
                    "La URL no puede apuntar a una dirección IP "
                    "privada, local o reservada."
                )
            })

        return

    if port is None:
        port = 443 if parsed_url.scheme.lower() == "https" else 80

    try:
        address_info = socket.getaddrinfo(
            hostname,
            port,
            type=socket.SOCK_STREAM,
        )
    except (socket.gaierror, socket.herror, OSError):
        # Un fallo DNS representa indisponibilidad del enlace,
        # no necesariamente una URL insegura.
        # httpx registrará posteriormente el fallo de conexión.
        return

    resolved_addresses: set[str] = {
        cast(str, item[4][0])
        for item in address_info
    }

    for resolved_address in resolved_addresses:
        if not _is_public_ip_address(resolved_address):
            raise ValidationError({
                field_name: (
                    "La URL resuelve a una dirección de red "
                    "privada, local o reservada."
                )
            })


# Compatibilidad interna con el checker y sus pruebas existentes.
_validate_safe_http_url = validate_safe_http_url


class LinkCheckOutcome(NamedTuple):
    """Resultado de una petición de comprobación."""

    status_code: int | None
    is_active: bool
    reason: str = ""


CheckReason = models.LinkCheckLog.CheckReason

# Motivo de OpenSSL → motivo legible. El orden importa: se usa el primero que aparece.
_CERTIFICATE_REASONS = (
    ("Hostname mismatch", CheckReason.CERTIFICATE_HOSTNAME),
    ("certificate has expired", CheckReason.CERTIFICATE_EXPIRED),
    ("self-signed certificate", CheckReason.CERTIFICATE_SELF_SIGNED),
    ("self signed certificate", CheckReason.CERTIFICATE_SELF_SIGNED),
)
# Cadena incompleta: falta el certificado intermedio. Los navegadores lo
# descargan solos (AIA) y abren el sitio; Python no.
_INCOMPLETE_CHAIN = "unable to get local issuer certificate"
_DNS_ERRORS = (
    "Name or service not known",
    "Temporary failure in name resolution",
    "nodename nor servname",
    "getaddrinfo failed",
    "No address associated with hostname",
)


def _request_status(url: str, *, verify: bool = True) -> int:
    """Código HTTP de un GET sin seguir redirecciones ni descargar el cuerpo."""
    timeout = httpx.Timeout(
        LINK_CHECK_RESPONSE_TIMEOUT_SECONDS,
        connect=LINK_CHECK_CONNECT_TIMEOUT_SECONDS,
    )
    with httpx.Client(timeout=timeout, follow_redirects=False, verify=verify) as client:
        with client.stream("GET", url, headers={"User-Agent": LINK_CHECK_USER_AGENT}) as response:
            return response.status_code


def _status_outcome(status_code: int, reason: str = "") -> LinkCheckOutcome:
    active = _is_successful_link_status(status_code)
    return LinkCheckOutcome(
        status_code,
        active,
        reason if active else CheckReason.HTTP_ERROR,
    )


def _network_reason(exc: Exception) -> str:
    if isinstance(exc, httpx.ConnectTimeout):
        return CheckReason.CONNECT_TIMEOUT
    if isinstance(exc, httpx.TimeoutException):
        return CheckReason.READ_TIMEOUT
    message = str(exc)
    if any(text in message for text in _DNS_ERRORS):
        return CheckReason.DNS_ERROR
    return CheckReason.CONNECTION_ERROR


def _perform_link_check(
    url: str,
) -> LinkCheckOutcome:
    """
    Ejecuta la petición HTTP para comprobar la disponibilidad
    de un enlace y explica el resultado.

    No sigue redirecciones automáticamente. Una respuesta 3xx
    ya demuestra que el servidor respondió y evita consultar
    destinos de redirección no validados.

    - Certificado con la cadena incompleta: se repite sin validar la cadena
      y decide el código HTTP, como hace un navegador. Un certificado de otro
      dominio, vencido o autofirmado sigue siendo un fallo.
    - Timeout o error de red: un reintento antes de contar el fallo.
    """
    for attempt in range(2):
        try:
            return _status_outcome(_request_status(url))
        except httpx.ConnectError as exc:
            message = str(exc)
            if "CERTIFICATE_VERIFY_FAILED" in message:
                if _INCOMPLETE_CHAIN in message:
                    try:
                        return _status_outcome(
                            _request_status(url, verify=False),
                            CheckReason.INCOMPLETE_CERTIFICATE,
                        )
                    except httpx.HTTPError as retry_exc:
                        return LinkCheckOutcome(None, False, _network_reason(retry_exc))
                reason = next(
                    (value for text, value in _CERTIFICATE_REASONS if text in message),
                    CheckReason.CERTIFICATE_INVALID,
                )
                return LinkCheckOutcome(None, False, reason)
            failure = exc
        except httpx.HTTPError as exc:
            failure = exc
        except Exception:
            return LinkCheckOutcome(None, False, CheckReason.CONNECTION_ERROR)
        if attempt == 0:
            time.sleep(LINK_CHECK_RETRY_DELAY_SECONDS)
    return LinkCheckOutcome(None, False, _network_reason(failure))


@transaction.atomic
def publish_platform(
    *,
    platform: models.Platform,
    user,
) -> models.Platform:
    """
    Publica una plataforma previamente validada.
    """

    platform = (
        models.Platform.all_objects
        .select_for_update()
        .get(pk=platform.pk)
    )

    validate_platform_for_publication(platform)

    now = timezone.now()

    platform.status = models.Platform.Status.PUBLICADO
    platform.validated_by = user
    platform.validated_at = now
    platform.updated_by = user
    platform.updated_at = now

    platform.save(
        update_fields=[
            "status",
            "validated_by",
            "validated_at",
            "updated_by",
            "updated_at",
        ]
    )

    return platform


@transaction.atomic
def mark_platform_obsolete(
    *,
    platform: models.Platform,
    user,
) -> models.Platform:
    """
    Marca como obsoleta una plataforma actualmente publicada.
    """

    platform = (
        models.Platform.all_objects
        .select_for_update()
        .get(pk=platform.pk)
    )

    validate_platform_for_obsolete(platform)

    now = timezone.now()

    platform.status = models.Platform.Status.OBSOLETO
    platform.finish_period = timezone.localdate()
    platform.updated_by = user
    platform.updated_at = now

    platform.save(
        update_fields=[
            "status",
            "finish_period",
            "updated_by",
            "updated_at",
        ]
    )

    return platform


@transaction.atomic
def reactivate_platform(
    *,
    platform: models.Platform,
    user,
) -> models.Platform:
    """
    Regresa una plataforma obsoleta a borrador para una nueva revisión.
    """

    platform = (
        models.Platform.all_objects
        .select_for_update()
        .get(pk=platform.pk)
    )

    validate_platform_for_reactivation(platform)

    now = timezone.now()

    platform.status = models.Platform.Status.BORRADOR
    platform.finish_period = None

    platform.validated_by = None
    platform.validated_at = None

    platform.updated_by = user
    platform.updated_at = now

    platform.save(
        update_fields=[
            "status",
            "finish_period",
            "validated_by",
            "validated_at",
            "updated_by",
            "updated_at",
        ]
    )

    return platform


def prepare_platform_link_check(
    *,
    platform: models.Platform,
    user,
    url: str | None = None,
) -> models.LinkCheckLog:
    """
    Registra (si se envía) la URL pública de una plataforma y devuelve su
    registro vigente, que es el que se pondrá en la cola de verificación.

    ``base_api_url`` representa la API utilizada para cosecha y no
    se utiliza como URL pública. Si no se suministra ``url``, se verifica
    la URL del último registro del historial.
    """

    platform_snapshot = (
        models.Platform.all_objects
        .get(pk=platform.pk)
    )

    if platform_snapshot.is_deleted:
        raise ValidationError({
            "detail": (
                "No se puede verificar el enlace de "
                "una plataforma eliminada."
            )
        })

    if url is not None and str(url).strip():
        register_link_url(
            platform=platform_snapshot,
            url=str(url).strip(),
            user=user,
        )
    current = latest_platform_link_log(platform_snapshot)
    if current is None:
        raise ValidationError({"url": "La plataforma no tiene una URL pública registrada."})
    return current


def check_link_context(
    *,
    platform: models.Platform,
    user,
    journal_platform=None,
    expected_log_id=None,
    check_run_id=None,
) -> models.LinkCheckLog:
    """Verifica la URL vigente de un contexto Platform o Journal-Platform."""
    if platform.is_deleted:
        raise ValidationError({"detail": "No se puede verificar una plataforma eliminada."})
    if journal_platform is None:
        latest_log = latest_platform_link_log(platform)
    else:
        if (
            journal_platform.is_deleted
            or journal_platform.journal.is_deleted
            or journal_platform.platform_id != platform.pk
        ):
            raise ValidationError({"journal_platform": "La relación no está vigente."})
        latest_log = latest_journal_link_log(journal_platform)
    if latest_log is None:
        raise ValidationError({"url": "No existe una URL vigente para este contexto."})
    if expected_log_id is not None and latest_log.pk != expected_log_id:
        return latest_log

    resolved_url = latest_log.url.strip()
    try:
        _validate_safe_http_url(resolved_url)
    except ValidationError:
        # Bloquear un destino inseguro también registra una comprobación fallida.
        outcome = LinkCheckOutcome(None, False, CheckReason.BLOCKED_DESTINATION)
    else:
        outcome = LinkCheckOutcome(*_perform_link_check(resolved_url))
    status_code, is_active = outcome.status_code, outcome.is_active
    check_reason = outcome.reason
    if not is_active and not check_reason:
        check_reason = CheckReason.HTTP_ERROR if status_code else CheckReason.CONNECTION_ERROR
    checked_at = timezone.now()
    with transaction.atomic():
        # HTTP ya terminó. Serializar sobre el recurso estable evita incrementos
        # perdidos aunque cada comprobación produzca un evento nuevo.
        platform = models.Platform.objects.select_for_update().get(pk=platform.pk)
        if journal_platform is not None:
            from apps.journal.models import SharedJournalPlatform

            journal_platform = SharedJournalPlatform.objects.select_related("journal").filter(
                pk=journal_platform.pk, journal__deleted_at__isnull=True,
            ).first()
            if journal_platform is None:
                raise ValidationError({"journal_platform": "La relación ya no está vigente."})
        current = (
            latest_platform_link_log(platform) if journal_platform is None
            else latest_journal_link_log(journal_platform)
        )
        if current is None:
            raise ValidationError({"url": "El contexto ya no tiene URL vigente."})
        if current.url.strip() != resolved_url or (
            expected_log_id is not None and current.pk != expected_log_id
        ):
            return current
        if current.pk != latest_log.pk and models.LinkCheckLog.objects.filter(
            platform=platform, journal_platform=journal_platform,
            pk__gt=latest_log.pk, last_check__isnull=True,
        ).exists():
            # También descarta una respuesta anterior a un cambio A → B → A.
            return current
        fail_count = 0 if is_active else (
            current.fail_count + 1
            if current.last_check is not None and not current.is_active else 1
        )
        return models.LinkCheckLog.objects.create(
            platform=platform,
            journal_platform=journal_platform,
            url=resolved_url,
            fail_count=fail_count,
            http_status_code=status_code,
            is_active=is_active,
            last_check=checked_at,
            check_reason=check_reason,
            failure_notified_at=None if is_active else current.failure_notified_at,
            # La procedencia pertenece a este evento, no al anterior. El
            # contador y la marca del incidente sí se leen del estado vigente.
            check_run_id=check_run_id,
            created_by=user,
        )


def current_link_logs():
    """Una URL por contexto, ordenada con la misma regla que los helpers manuales.

    La subconsulta se aplica ANTES de filtrar por disponibilidad o fallos.
    Una URL nueva sin verificar sustituye cualquier resultado histórico.
    """
    public = models.LinkCheckLog.objects.filter(
        platform_id=OuterRef("platform_id"), journal_platform__isnull=True,
    ).order_by(*LINK_LOG_ORDERING).values("pk")[:1]
    journal = models.LinkCheckLog.objects.filter(
        journal_platform_id=OuterRef("journal_platform_id"),
    ).order_by(*LINK_LOG_ORDERING).values("pk")[:1]
    return models.LinkCheckLog.objects.filter(
        platform__deleted_at__isnull=True,
    ).filter(
        Q(journal_platform__isnull=True, pk=Subquery(public))
        | Q(
            journal_platform__deleted_at__isnull=True,
            journal_platform__journal__deleted_at__isnull=True,
            journal_platform__platform_id=F("platform_id"),
            pk=Subquery(journal),
        )
    )


def pending_link_retries():
    return current_link_logs().filter(
        last_check__isnull=False, is_active=False,
        fail_count__gt=0, fail_count__lt=LINK_FAILURE_THRESHOLD,
    )


def confirmed_link_failures():
    return current_link_logs().filter(
        last_check__isnull=False, is_active=False,
        fail_count__gte=LINK_FAILURE_THRESHOLD,
    )
