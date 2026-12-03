"""Mantener DOAJ y OpenAlex asociadas a todo el catálogo.

``0014_enrich_doaj_openalex_platforms`` asoció ambas plataformas, que son
globales y multidisciplinarias, a todos los idiomas y programas existentes en
ese momento. ``harvesting/0014_seed_program_journals`` se ejecuta después y
crea idiomas nuevos (p. ej. "serbio") que quedaban sin asociar. Esta migración
completa las asociaciones faltantes con la misma forma que 0014: idiomas y
programas como selección manual, áreas derivadas de los programas.
"""

from django.db import migrations


def _active_relation(model, *, user_id, manual=True, derived=False, **lookup):
    relation = model.objects.filter(**lookup).first()
    values = {
        "deleted_at": None,
        "deleted_by_id": None,
        "delete_explanation": None,
        "is_manual": manual,
        "is_derived": derived,
    }
    if relation is None:
        model.objects.create(**lookup, created_by_id=user_id, **values)
    elif any(getattr(relation, field) != value for field, value in values.items()):
        model.objects.filter(pk=relation.pk).update(**values)


def complete_catalog_coverage(apps, schema_editor):
    User = apps.get_model("account", "User")
    Platform = apps.get_model("platforms", "Platform")
    Language = apps.get_model("catalog", "Language")
    AcademicProgram = apps.get_model("catalog", "AcademicProgram")
    ProgramArea = apps.get_model("catalog", "SharedAcademicProgramKnowledgeArea")
    PlatformLanguage = apps.get_model("platforms", "SharedPlatformLanguage")
    PlatformProgram = apps.get_model("platforms", "SharedPlatformAcademicProgram")
    PlatformArea = apps.get_model("platforms", "SharedPlatformKnowledgeArea")

    user = User.objects.filter(code=0).first()
    platforms = Platform.objects.filter(name__iexact="DOAJ") | Platform.objects.filter(
        name__iexact="OpenAlex"
    )
    if user is None or not platforms.exists():
        return

    language_ids = list(Language.objects.filter(deleted_at__isnull=True).values_list("pk", flat=True))
    program_ids = list(
        AcademicProgram.objects.filter(deleted_at__isnull=True).values_list("pk", flat=True)
    )
    area_ids = list(
        ProgramArea.objects.filter(
            academic_program__deleted_at__isnull=True,
            knowledge_area__deleted_at__isnull=True,
        )
        .values_list("knowledge_area_id", flat=True)
        .distinct()
    )

    for platform in platforms:
        for language_id in language_ids:
            _active_relation(
                PlatformLanguage, user_id=user.pk, platform_id=platform.pk, language_id=language_id
            )
        for program_id in program_ids:
            _active_relation(
                PlatformProgram,
                user_id=user.pk,
                platform_id=platform.pk,
                academic_program_id=program_id,
            )
        for area_id in area_ids:
            _active_relation(
                PlatformArea,
                user_id=user.pk,
                manual=False,
                derived=True,
                platform_id=platform.pk,
                knowledge_area_id=area_id,
            )


class Migration(migrations.Migration):

    dependencies = [
        ("harvesting", "0014_seed_program_journals"),
        ("platforms", "0015_linkchecklog_check_reason"),
    ]

    operations = [
        migrations.RunPython(complete_catalog_coverage, reverse_code=migrations.RunPython.noop),
    ]
