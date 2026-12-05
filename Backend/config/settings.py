import os

from celery.schedules import crontab
from kombu import Exchange, Queue
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

from .base import *
from corsheaders.defaults import default_headers

load_dotenv()

def env_bool(name, default=False):
    return os.getenv(name, str(default)).lower() in {"1", "true", "yes", "on"}

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", os.getenv("SECRET_KEY"))
DEBUG = os.getenv("DJANGO_DEBUG", "False").lower() in {"1", "true", "yes", "on"}
ROOT_URLCONF = "project.urls"
AUTH_USER_MODEL = "account.User"
WSGI_APPLICATION = "project.wsgi.application"
ASGI_APPLICATION = "project.asgi.application"

ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("ALLOWED_HOSTS", "localhost").split(",")
    if host.strip()
]
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]
CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]

CORS_ALLOW_ALL_ORIGINS = env_bool("CORS_ALLOW", False)
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = (*default_headers, "x-chat-token")
CORS_EXPOSE_HEADERS = ["Retry-After"]
if not DEBUG and CORS_ALLOW_ALL_ORIGINS:
    raise ImproperlyConfigured(
        "CORS_ALLOW no puede habilitarse junto con credenciales en producción."
    )
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")
DEFAULT_FROM_EMAIL = os.getenv(
    "DEFAULT_FROM_EMAIL",
    os.getenv("RESEND_FROM_EMAIL", "onboarding@resend.dev"),
)
RESEND_FROM_EMAIL = DEFAULT_FROM_EMAIL
SUPERADMIN_EMAIL = os.getenv("SUPERADMIN_EMAIL", "").strip()
CELERY_BROKER_URL = os.getenv(
    "CELERY_BROKER_URL",
    "amqp://harvest:harvest@rabbitmq:5672//",
)
CELERY_TASK_DEFAULT_QUEUE = "harvesting"
# `harvesting` admite prioridad (0–10, mayor = antes): cosecha y verificación
# automática salen con 1; la verificación de enlaces pedida a mano, con 5 o 9
# (apps/platforms/link_queue.py). Las colas del agente no cambian.
# Cambiar los argumentos de una cola existente exige recrearla en RabbitMQ
# (Backend/docs/MONITOREO_ENLACES.md §12, despliegue).
CELERY_TASK_QUEUES = (
    Queue(
        "harvesting", Exchange("harvesting"), routing_key="harvesting",
        queue_arguments={"x-max-priority": 10},
    ),
    Queue("agent", Exchange("agent"), routing_key="agent"),
    Queue("agent-control", Exchange("agent-control"), routing_key="agent-control"),
)
CELERY_TASK_DEFAULT_PRIORITY = 1
CELERY_TASK_ROUTES = {
    "apps.agent.process_turn": {"queue": "agent"},
    "apps.agent.advance_switch": {"queue": "agent-control"},
    "apps.agent.reconcile": {"queue": "agent-control"},
    "apps.harvesting.process_harvest_step": {"queue": "harvesting"},
}
CELERY_TASK_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_IGNORE_RESULT = True
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_ENABLE_UTC = True
CELERY_TIMEZONE = "UTC"
CELERY_BEAT_SCHEDULE = {
    "rag-reconcile-every-2m": {
        "task": "apps.agent.reconcile_rag", "schedule": 120.0,
    },
    "agent-reconcile-every-30s": {
        "task": "apps.agent.reconcile", "schedule": 30.0,
    },
    "harvesting-run-due-every-5m": {
        "task": "apps.scheduler.tasks.dispatch_http_job",
        "schedule": crontab(minute="*/5"),
        "kwargs": {"job": "harvesting_due"},
    },
    "platforms-check-links-every-4h": {
        "task": "apps.scheduler.tasks.dispatch_http_job",
        "schedule": crontab(minute=0, hour="*/4"),
        "kwargs": {"job": "check_links"},
    },
    "platforms-check-failed-links-every-15m": {
        "task": "apps.scheduler.tasks.dispatch_http_job",
        "schedule": crontab(minute="*/15"),
        "kwargs": {"job": "check_failed_links"},
    },
    # Diario e idempotente: si un día no se ejecuta, el siguiente se pone al día.
    "audit-archive-daily": {
        "task": "apps.scheduler.tasks.archive_audit_semesters",
        "schedule": crontab(minute=0, hour=3),
    },
}
SCHEDULER_API_URL = os.getenv("SCHEDULER_API_URL", "http://backend:8000")
SCHEDULER_API_TOKEN = os.getenv("SCHEDULER_API_TOKEN", "")
AGENT_SNAPSHOT_CACHE_SECONDS = max(
    0, int(os.getenv("AGENT_SNAPSHOT_CACHE_SECONDS", "300"))
)
AGENT_DEFAULT_MODEL = os.getenv("AGENT_DEFAULT_MODEL", "qwen")
if AGENT_DEFAULT_MODEL not in {"qwen", "glm", "llama"}:
    raise ImproperlyConfigured("AGENT_DEFAULT_MODEL debe ser qwen, glm o llama.")
AGENT_URL = os.getenv("AGENT_URL", "http://biblioteca-agent:8000").strip()
AGENT_SERVICE_API_KEY = os.getenv("AGENT_SERVICE_API_KEY", "")
RAG_ENABLED = env_bool("RAG_ENABLED", True)
RAG_ENCODER_URL = os.getenv("RAG_ENCODER_URL", "http://agent-embeddings:8000")
RAG_QUERY_TIMEOUT_SECONDS = max(0.1, float(os.getenv("RAG_QUERY_TIMEOUT_SECONDS", "3")))
RAG_INDEX_TIMEOUT_SECONDS = max(1, float(os.getenv("RAG_INDEX_TIMEOUT_SECONDS", "60")))
RAG_BOOTSTRAP_TIMEOUT_SECONDS = max(1, float(os.getenv("RAG_BOOTSTRAP_TIMEOUT_SECONDS", "900")))
# Perfil calibrado con fixtures ES/EN y comprobado con consultas PT separadas.
RAG_MIN_SIMILARITY = float(os.getenv("RAG_MIN_SIMILARITY", "0.879637"))
RAG_MAX_SIMILARITY_GAP = float(os.getenv("RAG_MAX_SIMILARITY_GAP", "0.006665"))
if not 0 <= RAG_MIN_SIMILARITY <= 1 or not 0 <= RAG_MAX_SIMILARITY_GAP <= 1:
    raise ImproperlyConfigured("Los límites de similitud RAG deben estar entre 0 y 1.")
AGENT_TIMEOUT_SECONDS = max(60, int(os.getenv("AGENT_TIMEOUT_SECONDS", "5400")))
AGENT_MAX_PENDING = max(1, int(os.getenv("AGENT_MAX_PENDING", "64")))

# AuditCompressor: consulta de auditoría archivada (solo lectura desde el Backend).
AUDIT_COMPRESSOR_URL = os.getenv("AUDIT_COMPRESSOR_URL", "http://audit-compressor:8000").strip()
AUDIT_COMPRESSOR_API_KEY = os.getenv("AUDIT_COMPRESSOR_API_KEY", "").strip()
AUDIT_COMPRESSOR_TIMEOUT_SECONDS = max(
    5, int(os.getenv("AUDIT_COMPRESSOR_TIMEOUT_SECONDS", "120"))
)
# Semestres en hora local: debe coincidir con "timezone" de AuditCompressor/config/config.yaml.
AUDIT_ARCHIVE_TIMEZONE = os.getenv("AUDIT_ARCHIVE_TIMEZONE", "America/Bogota")
# Días de espera tras el fin de un semestre antes de comprimirlo.
AUDIT_ARCHIVE_GRACE_DAYS = max(0, int(os.getenv("AUDIT_ARCHIVE_GRACE_DAYS", "7")))

LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "filters": {"anonymous_chat": {"()": "apps.agent.privacy.AnonymousAccessFilter"}},
    "loggers": {name: {"filters": ["anonymous_chat"]} for name in ("uvicorn.access", "gunicorn.access", "django.server")},
}
LINK_FAILURE_FRONTEND_URL = os.getenv("LINK_FAILURE_FRONTEND_URL", "")
FRONTEND_LOGIN_URL = os.getenv(
    "FRONTEND_LOGIN_URL",
    "https://repositorio-biblioteca-frontend.vercel.app/admin/login",
)
SECURE_DEPLOYMENT = env_bool("SECURE_DEPLOYMENT", False)
SECURE_SSL_REDIRECT = SECURE_DEPLOYMENT
SECURE_HSTS_SECONDS = int(os.getenv(
    "SECURE_HSTS_SECONDS",
    "31536000" if SECURE_DEPLOYMENT else "0",
))
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool(
    "SECURE_HSTS_INCLUDE_SUBDOMAINS",
    SECURE_DEPLOYMENT,
)
SECURE_HSTS_PRELOAD = env_bool("SECURE_HSTS_PRELOAD", SECURE_DEPLOYMENT)
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
if SECURE_DEPLOYMENT:
    # Solo debe habilitarse cuando el proxy elimina la cabecera entrante y
    # escribe su propio X-Forwarded-Proto.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = SECURE_DEPLOYMENT or not DEBUG
SESSION_COOKIE_AGE = 15 * 60
SESSION_COOKIE_NAME = os.getenv("SESSION_COOKIE_NAME", "sessionid")
SESSION_COOKIE_PATH = "/"
# La renovación por inactividad la hace ThrottledSessionRenewalMiddleware
# (apps.core.middleware) como máximo cada SESSION_RENEWAL_INTERVAL segundos,
# en lugar de escribir la sesión en la base en cada petición.
SESSION_SAVE_EVERY_REQUEST = False
SESSION_RENEWAL_INTERVAL = min(
    max(0, int(os.getenv("SESSION_RENEWAL_INTERVAL", "60"))),
    SESSION_COOKIE_AGE,
)
CSRF_COOKIE_NAME = os.getenv("CSRF_COOKIE_NAME", "csrftoken")
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
CSRF_COOKIE_PATH = "/"
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

for _cookie_name, _cookie_secure in (
    (SESSION_COOKIE_NAME, SESSION_COOKIE_SECURE),
    (CSRF_COOKIE_NAME, CSRF_COOKIE_SECURE),
):
    if _cookie_name.startswith("__Host-") and not _cookie_secure:
        raise ImproperlyConfigured(
            f"{_cookie_name} requiere una cookie Secure."
        )
if SECURE_DEPLOYMENT and (
    not SESSION_COOKIE_NAME.startswith("__Host-")
    or not CSRF_COOKIE_NAME.startswith("__Host-")
):
    raise ImproperlyConfigured(
        "SECURE_DEPLOYMENT requiere nombres de cookie con prefijo __Host-."
    )

MFA_ENROLLMENT_TTL = max(60, int(os.getenv("MFA_ENROLLMENT_TTL", "600")))
RECENT_AUTH_AGE = max(60, int(os.getenv("RECENT_AUTH_AGE", "300")))
NUM_PROXIES = max(0, int(os.getenv("NUM_PROXIES", "1")))
REST_FRAMEWORK["NUM_PROXIES"] = NUM_PROXIES

if os.getenv("DJANGO_TESTING", "").lower() in {"1", "true", "yes", "on"}:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "test.sqlite3",
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("POSTGRES_DB", os.getenv("DATABASE_NAME")),
            "USER": os.getenv("POSTGRES_USER", os.getenv("DATABASE_USER")),
            "PASSWORD": os.getenv(
                "POSTGRES_PASSWORD",
                os.getenv("DATABASE_PASSWORD"),
            ),
            "HOST": os.getenv(
                "POSTGRES_HOST",
                os.getenv("DATABASE_HOST", "db"),
            ),
            "PORT": os.getenv(
                "POSTGRES_PORT",
                os.getenv("DATABASE_PORT", "5432"),
            ),
            "OPTIONS": {"sslmode": os.getenv("DATABASE_SSLMODE", "require")},
            # El pool sustituye a las conexiones persistentes; Django no admite
            # ambos mecanismos a la vez.
            "CONN_MAX_AGE": 0,
        }
    }

    # Pool de conexiones de psycopg (Django >= 5.1). Solo se activa en el
    # servicio web: Celery prefork cierra el pool al terminar cada tarea, por
    # lo que en worker/beat añadiría aperturas de conexión en lugar de evitarlas.
    if env_bool("DATABASE_POOL", False):
        _pool_min_size = max(1, int(os.getenv("DATABASE_POOL_MIN_SIZE", "2")))
        DATABASES["default"]["OPTIONS"]["pool"] = {
            "min_size": _pool_min_size,
            "max_size": max(
                _pool_min_size,
                int(os.getenv("DATABASE_POOL_MAX_SIZE", "4")),
            ),
            # Segundos que una petición espera una conexión libre.
            "timeout": float(os.getenv("DATABASE_POOL_TIMEOUT", "10")),
            # Cierra conexiones ociosas antes de que el proveedor las corte.
            "max_idle": float(os.getenv("DATABASE_POOL_MAX_IDLE", "300")),
        }

# --- Almacenamiento S3 (RustFS) ---
S3_ENDPOINT = os.getenv("S3_ENDPOINT", "")
S3_PUBLIC_ENDPOINT = os.getenv("S3_PUBLIC_ENDPOINT", S3_ENDPOINT)
S3_BUCKET = os.getenv("S3_BUCKET", "imagenes")
S3_REGION = os.getenv("S3_REGION", "us-east-1")
S3_ACCESS_KEY = os.getenv(
    "S3_ACCESS_KEY",
    os.getenv("RUSTFS_ACCESS_KEY", ""),
)
S3_SECRET_KEY = os.getenv(
    "S3_SECRET_KEY",
    os.getenv("RUSTFS_SECRET_KEY", ""),
)
S3_MAX_IMAGE_SIZE = max(
    1,
    int(os.getenv("S3_MAX_IMAGE_SIZE", str(5 * 1024 * 1024))),
)
S3_ALLOWED_IMAGE_CONTENT_TYPES = tuple(
    item.strip()
    for item in os.getenv(
        "S3_ALLOWED_IMAGE_CONTENT_TYPES",
        "image/jpeg,image/png,image/gif,image/webp",
    ).split(",")
    if item.strip()
)

SPECTACULAR_SETTINGS = {
    "TITLE": "API Sistema de Revistas",
    "DESCRIPTION": "Documentación de los endpoints del sistema.",
    "VERSION": "1.0.0",
}

LANGUAGE_CODE = "es-mx"
TIME_ZONE = "America/Bogota"
