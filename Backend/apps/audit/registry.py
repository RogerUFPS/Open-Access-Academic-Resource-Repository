"""
Registro centralizado de modelos a auditar mediante django-auditlog.
"""
import logging
from auditlog.registry import auditlog

logger = logging.getLogger(__name__)


def register_auditlog_models():
    """
    Registra los modelos cubiertos por la bitácora general. El chat anónimo
    queda fuera; la revisión RAG y las acciones de superadmin tienen su
    propio historial.
    """
    from apps.account.models import AccessPreset, User
    from apps.catalog.models import (
        AcademicProgram,
        Country,
        Editorial,
        Institution,
        KnowledgeArea,
        Language,
        MaterialType,
        SharedAcademicProgramKnowledgeArea,
    )
    from apps.harvesting.models import (
        Harvest,
        Schedule,
        ScheduleEvent,
    )
    from apps.journal.models import (
        Journal,
        License,
        SharedJournalAcademicProgram,
        SharedJournalCountry,
        SharedJournalKnowledgeArea,
        SharedJournalLanguage,
        SharedJournalLicense,
        SharedJournalMaterialType,
        SharedJournalPlatform,
    )
    from apps.platforms.models import (
        LinkCheckLog,
        Platform,
        SharedPlatformAcademicProgram,
        SharedPlatformCountry,
        SharedPlatformKnowledgeArea,
        SharedPlatformLanguage,
        SharedPlatformMaterialType,
        SharedPlatformSupport,
        ValidSintaxis,
    )

    models_config = [
        # Catálogo
        (Institution, {}),
        (Language, {}),
        (Country, {}),
        (MaterialType, {}),
        (Editorial, {}),
        (KnowledgeArea, {}),
        (AcademicProgram, {}),
        (SharedAcademicProgramKnowledgeArea, {}),

        # Plataformas (se excluye la clave secreta encriptada por seguridad)
        (Platform, {"exclude_fields": ["encrypted_api_key"]}),
        (ValidSintaxis, {}),
        (LinkCheckLog, {}),
        (SharedPlatformSupport, {}),
        (SharedPlatformLanguage, {}),
        (SharedPlatformCountry, {}),
        (SharedPlatformKnowledgeArea, {}),
        (SharedPlatformMaterialType, {}),
        (SharedPlatformAcademicProgram, {}),

        # Revistas
        (Journal, {}),
        (License, {}),
        (SharedJournalLanguage, {}),
        (SharedJournalLicense, {}),
        (SharedJournalCountry, {}),
        (SharedJournalKnowledgeArea, {}),
        (SharedJournalMaterialType, {}),
        (SharedJournalAcademicProgram, {}),
        (SharedJournalPlatform, {}),

        # Cosechas
        (Schedule, {"m2m_fields": {"platforms"}}),
        (ScheduleEvent, {}),
        (Harvest, {}),

        # Usuarios (se excluye la contraseña y session_key por seguridad)
        (User, {"exclude_fields": ["password", "session_key", "mfa_secret"], "m2m_fields": {"presets"}}),
        (AccessPreset, {}),
    ]

    for model, kwargs in models_config:
        try:
            if not auditlog.contains(model):
                auditlog.register(model, **kwargs)
        except Exception as exc:
            logger.warning("No se pudo registrar %s en auditlog: %s", model.__name__, exc)
