"""Publicación inicial autorizada del catálogo distribuido, sin HTTP ni reactivaciones.

Reglas congeladas de publicación de diciembre de 2026. Las verificaciones de
enlaces conservan sus fechas originales: esta migración no simula visitas.
"""
import gzip
import json
from pathlib import Path
from urllib.parse import quote

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.validators import URLValidator
from django.db import migrations, models
from django.utils import timezone


IMAGE_KEY = "delivery/v1/temp.png"
DATA = Path(__file__).resolve().parents[2] / "harvesting" / "migration_data"


def publish(apps, schema_editor):
    alias = schema_editor.connection.alias

    def rows(label):
        return apps.get_model(label).objects.using(alias).filter(deleted_at__isnull=True)

    user = apps.get_model("account.User").objects.using(alias).get(code=0)
    base = (settings.S3_PUBLIC_ENDPOINT or settings.S3_ENDPOINT).rstrip("/")
    image = f"{base}/{quote(settings.S3_BUCKET, safe='')}/{IMAGE_KEY}"
    try:
        if not settings.S3_BUCKET or len(image) > 500:
            raise ValidationError("Configuración de imágenes incompleta.")
        URLValidator(schemes=["http", "https"])(image)
    except ValidationError as exc:
        raise ImproperlyConfigured(
            "Configure S3_PUBLIC_ENDPOINT (URL pública HTTP/HTTPS válida) y S3_BUCKET "
            "en Backend/.env antes de publicar el catálogo inicial."
        ) from exc
    now = timezone.now()
    latest_public, latest_journal = {}, {}
    for log in rows("platforms.LinkCheckLog").order_by("-created_at", "-pk"):
        target = latest_journal if log.journal_platform_id else latest_public
        key = log.journal_platform_id or log.platform_id
        target.setdefault(key, bool(log.last_check is not None and log.is_active))

    # Nunca publicar elementos ajenos al manifiesto ni restaurar eliminados.
    published = set()
    for platform in rows("platforms.Platform").filter(name__in=["doaj", "openalex"]):
        if platform.status == "obsoleto":
            continue
        valid = bool(platform.name.strip() and platform.start_period
                     and (not platform.finish_period or platform.finish_period >= platform.start_period)
                     and platform.valid_sintaxis_id
                     and rows("platforms.ValidSintaxis").filter(pk=platform.valid_sintaxis_id).exists()
                     and latest_public.get(platform.pk))
        valid = valid and not (platform.encrypted_api_key and not platform.base_api_url)
        valid = valid and bool(platform.base_api_url) == bool(platform.is_harvestable)
        for label, field in (
            ("SharedPlatformSupport", "institution"), ("SharedPlatformCountry", "country"),
            ("SharedPlatformMaterialType", "material_type"), ("SharedPlatformLanguage", "language"),
        ):
            relations = rows("platforms." + label).filter(
                platform_id=platform.pk, **{field + "__deleted_at__isnull": True})
            valid = valid and (relations.filter(is_manual=True).exists() or relations.filter(is_derived=True).exists())
        if not valid:
            continue
        updates = {}
        if not platform.url_image:
            updates.update(url_image=image, url_image_thumbnail=image)
        if platform.status == "borrador":
            updates.update(status="publicado", validated_by_id=user.pk, validated_at=now,
                           updated_by_id=user.pk, updated_at=now)
        if updates:
            rows("platforms.Platform").filter(pk=platform.pk).update(**updates)
        published.add(platform.pk)

    manifest = set()
    for filename in ("doaj_backend_harvest_650.json.gz", "doaj_program_journals_200.json.gz"):
        with gzip.open(DATA / filename, "rt", encoding="utf-8") as stream:
            manifest.update(row["issn"] for row in json.load(stream)["journals"])

    rows("journal.Journal").filter(issn__in=manifest).filter(
        models.Q(url_image__isnull=True) | models.Q(url_image=""),
    ).update(url_image=image, url_image_thumbnail=image)

    eligible = None
    for label, field in (
        ("SharedJournalLanguage", "language"), ("SharedJournalCountry", "country"),
        ("SharedJournalMaterialType", "material_type"), ("SharedJournalAcademicProgram", "academic_program"),
        ("SharedJournalLicense", "license"),
    ):
        ids = set(rows("journal." + label).filter(**{field + "__deleted_at__isnull": True})
                  .values_list("journal_id", flat=True))
        eligible = ids if eligible is None else eligible & ids
    serving = set(rows("journal.SharedJournalPlatform").filter(
        platform_id__in=published, pk__in=[pk for pk, valid in latest_journal.items() if valid],
    ).values_list("journal_id", flat=True))
    journals = rows("journal.Journal").filter(
        issn__in=manifest, pk__in=eligible & serving,
        publication_date__isnull=False, editorial__deleted_at__isnull=True,
        editorial__isnull=False,
    ).exclude(title="").exclude(issn="")
    count = 0
    for journal in journals:
        # Una despublicación humana previa no se revierte en una actualización.
        if journal.validated_at is not None:
            continue
        values = dict(active=True, validated_by_id=user.pk, validated_at=now,
                      updated_by_id=user.pk, updated_at=now)
        rows("journal.Journal").filter(pk=journal.pk).update(**values)
        count += 1
    print(f"\nEntrega v1: {len(published)} plataformas disponibles; {count} revistas publicadas.")


class Migration(migrations.Migration):
    dependencies = [
        ("platforms", "0017_link_check_priority_queue"),
        ("agent", "0006_rag_catalog_invalidation"),
        ("harvesting", "0014_seed_program_journals"),
    ]
    # Revertir el esquema no retira contenido que ya recibió aprobación.
    operations = [migrations.RunPython(publish, migrations.RunPython.noop)]
