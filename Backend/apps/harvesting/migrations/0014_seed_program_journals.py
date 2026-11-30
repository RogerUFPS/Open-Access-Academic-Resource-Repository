"""Replay the researched DOAJ selection with 200 journals per program."""

import gzip
import hashlib
import json
from datetime import datetime
from pathlib import Path

from django.db import migrations


DATA_FILE = Path(__file__).resolve().parent.parent / "migration_data" / "doaj_program_journals_200.json.gz"
DATA_SHA256 = "bccdc202b8e32836c5b4a9e8314768dd150d3b432966d6dc1aff2917021d74e3"
LANGUAGE_NAMES = {"sr": "serbio"}
COUNTRY_NAMES = {
    "AO": "angola", "BA": "bosnia y herzegovina", "BO": "bolivia",
    "CI": "costa de marfil", "CM": "camerún", "CU": "cuba",
    "DO": "república dominicana", "LU": "luxemburgo", "MT": "malta",
    "NI": "nicaragua", "NP": "nepal", "OM": "omán", "PA": "panamá",
    "TZ": "tanzania", "UG": "uganda", "UY": "uruguay",
}


def _flag(code):
    return "".join(chr(127397 + ord(character)) for character in code)


def _data():
    with gzip.open(DATA_FILE, "rb") as stream:
        payload = stream.read()
    if hashlib.sha256(payload).hexdigest() != DATA_SHA256:
        raise RuntimeError("La selección por programas no coincide con su checksum.")
    data = json.loads(payload)
    if len(data["program_counts"]) != 52 or min(data["program_counts"].values()) < 200:
        raise RuntimeError("La selección no contiene 200 revistas por programa.")
    return data


def _named(model, name, user_id):
    value = model.objects.filter(name__iexact=name).first()
    if value is None:
        return model.objects.create(name=name, created_by_id=user_id)
    model.objects.filter(pk=value.pk).update(
        deleted_at=None, deleted_by_id=None, delete_explanation=None,
    )
    return value


def _relation(model, *, user_id, defaults=None, **lookup):
    value = model.objects.filter(**lookup).first()
    fields = {"deleted_at": None, "deleted_by_id": None, "delete_explanation": None}
    if defaults:
        fields.update(defaults)
    if value is None:
        return model.objects.create(**lookup, created_by_id=user_id, **fields)
    model.objects.filter(pk=value.pk).update(**fields)
    return value


def seed_program_journals(apps, schema_editor):
    User = apps.get_model("account", "User")
    Country = apps.get_model("catalog", "Country")
    Editorial = apps.get_model("catalog", "Editorial")
    Language = apps.get_model("catalog", "Language")
    MaterialType = apps.get_model("catalog", "MaterialType")
    Program = apps.get_model("catalog", "AcademicProgram")
    Journal = apps.get_model("journal", "Journal")
    License = apps.get_model("journal", "License")
    JournalCountry = apps.get_model("journal", "SharedJournalCountry")
    JournalLanguage = apps.get_model("journal", "SharedJournalLanguage")
    JournalLicense = apps.get_model("journal", "SharedJournalLicense")
    JournalMaterial = apps.get_model("journal", "SharedJournalMaterialType")
    JournalPlatform = apps.get_model("journal", "SharedJournalPlatform")
    JournalProgram = apps.get_model("journal", "SharedJournalAcademicProgram")
    Platform = apps.get_model("platforms", "Platform")
    LinkLog = apps.get_model("platforms", "LinkCheckLog")
    Schedule = apps.get_model("harvesting", "Schedule")
    ScheduleEvent = apps.get_model("harvesting", "ScheduleEvent")
    Harvest = apps.get_model("harvesting", "Harvest")
    HarvestJournal = apps.get_model("harvesting", "HarvestJournal")

    data = _data()
    user = User.objects.filter(code=0).first()
    platform = Platform.objects.filter(name__iexact="DOAJ").first()
    material = MaterialType.objects.filter(name__iexact="revista").first()
    if user is None or platform is None or material is None:
        raise RuntimeError("Faltan el usuario sistema, DOAJ o el tipo Revista.")

    programs = {item.name.casefold(): item for item in Program.objects.all()}
    if set(data["program_counts"]) != set(programs):
        raise RuntimeError("Los programas del conjunto no coinciden con el catálogo.")

    selected_by_harvest = {}
    for journal_row in data["journals"]:
        sequence = journal_row["harvest_sequence"]
        selected_by_harvest[sequence] = selected_by_harvest.get(sequence, 0) + 1

    harvests = []
    for sequence, row in enumerate(data["harvests"], 1):
        started = datetime.fromisoformat(row["started_at"])
        finished = datetime.fromisoformat(row["finished_at"])
        schedule = Schedule.objects.create(
            frequency="once", max_quantity=row["max_quantity"],
            start_date=started, created_by_id=user.pk,
        )
        schedule.platforms.add(platform)
        event = ScheduleEvent.objects.create(
            schedule_id=schedule.pk, scheduled_for=started, state="completed",
            started_at=started, finished_at=finished, created_by_id=user.pk,
        )
        harvest = Harvest.objects.create(
            platform_id=platform.pk, schedule_id=schedule.pk, event_id=event.pk,
            max_quantity=row["max_quantity"], state=row["state"],
            records_added=selected_by_harvest.get(sequence, 0),
            records_updated=0,
            records_skipped=row["records_added"] - selected_by_harvest.get(sequence, 0),
            records_failed=row["records_failed"], api_cursor=row["api_cursor"],
            api_marker=row["api_marker"], api_page=row["api_page"],
            worker_checkpoint=row["worker_checkpoint"],
            worker_elapsed_milliseconds=row["worker_elapsed_milliseconds"],
            elapsed_seconds=row["elapsed_seconds"], started_at=started,
            finished_at=finished, created_by_id=user.pk,
        )
        harvests.append(harvest)

    actual_counts = {name: 0 for name in data["program_counts"]}
    for row in data["journals"]:
        harvested_at = datetime.fromisoformat(
            data["harvests"][row["harvest_sequence"] - 1]["finished_at"]
        )
        editorial = _named(Editorial, row["editorial"], user.pk)
        journal = Journal.objects.filter(issn__iexact=row["issn"]).first()
        values = {
            "title": row["title"], "editorial_id": editorial.pk,
            "publication_date": datetime.fromisoformat(row["publication_date"]).date(),
            "has_apc": row["has_apc"], "active": False,
            "url_image": None, "url_image_thumbnail": None,
            "validated_by_id": None, "validated_at": None,
            "fetched_at": harvested_at, "deleted_at": None,
            "deleted_by_id": None, "delete_explanation": None,
        }
        if journal is None:
            journal = Journal.objects.create(
                issn=row["issn"], created_by_id=user.pk, **values,
            )
        else:
            Journal.objects.filter(pk=journal.pk).update(
                **values, updated_by_id=user.pk, updated_at=harvested_at,
            )
            journal.refresh_from_db()

        for code in row["languages"]:
            language = Language.objects.filter(abbreviation__iexact=code).first()
            if language is None and code in LANGUAGE_NAMES:
                language = Language.objects.create(
                    abbreviation=code, name=LANGUAGE_NAMES[code], created_by_id=user.pk,
                )
            if language is None:
                raise RuntimeError(f"Falta el idioma {code!r} de {row['issn']}.")
            _relation(JournalLanguage, user_id=user.pk, journal_id=journal.pk, language_id=language.pk)
        for code in row["countries"]:
            country = Country.objects.filter(abbreviation__iexact=code).first()
            if country is None and code in COUNTRY_NAMES:
                country = Country.objects.create(
                    abbreviation=code, name=COUNTRY_NAMES[code],
                    emoji_flag=_flag(code), created_by_id=user.pk,
                )
            if country is None:
                raise RuntimeError(f"Falta el país {code!r} de {row['issn']}.")
            _relation(JournalCountry, user_id=user.pk, journal_id=journal.pk, country_id=country.pk)
        _relation(JournalMaterial, user_id=user.pk, journal_id=journal.pk, material_type_id=material.pk)
        for name in row["academic_programs"]:
            program = programs[name.casefold()]
            _relation(JournalProgram, user_id=user.pk, journal_id=journal.pk, academic_program_id=program.pk)
            actual_counts[name] += 1
        for name in row["licenses"]:
            license_obj = _named(License, name, user.pk)
            _relation(JournalLicense, user_id=user.pk, journal_id=journal.pk, license_id=license_obj.pk)

        journal_platform = _relation(
            JournalPlatform, user_id=user.pk,
            defaults={"start_period": platform.start_period, "finish_period": None,
                      "has_full_text": row["has_full_text"]},
            journal_id=journal.pk, platform_id=platform.pk,
        )
        page = row["evidence"]["official_page"]
        checked_at = datetime.fromisoformat(page["checked_at"])
        status = page["http_status"]
        active = status is not None and (200 <= status < 400 or status in {401, 403})
        LinkLog.objects.create(
            platform_id=platform.pk, journal_platform_id=journal_platform.pk,
            url=row["url"], fail_count=0 if active else 1,
            http_status_code=status, is_active=active, last_check=checked_at,
            created_by_id=user.pk,
        )
        HarvestJournal.objects.create(
            harvest_id=harvests[row["harvest_sequence"] - 1].pk,
            journal_id=journal.pk, result=row["result"],
        )

    if actual_counts != data["program_counts"]:
        raise RuntimeError("Las relaciones creadas no coinciden con las cuotas investigadas.")


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0009_seed_doaj_countries"),
        ("harvesting", "0013_enrich_doaj_journals"),
        ("platforms", "0014_enrich_doaj_openalex_platforms"),
    ]
    operations = [migrations.RunPython(seed_program_journals, migrations.RunPython.noop)]
