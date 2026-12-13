"""Align the seeded article search syntaxes with DOAJ and OpenAlex.

Evidence: https://doaj.org/docs/api/#search-api and the controlled queries in
quality-runs/rag-search-2026-12-11-concept-map/sintaxis-api-doaj.json.
"""
from django.db import migrations


DOAJ_OLD_FIELDS = {
    "title": "bibjson.title:{}",
    "subject": "index.classification:{}",
    "issn": "index.issn.exact:{}",
    "language": "index.language:{}",
}
DOAJ_FIELDS = {**DOAJ_OLD_FIELDS, "abstract": "abstract:{}", "phrase": '"{}"'}
OPENALEX_OLD_FIELDS = {"title": "search={}", "subject": "filter=topics.id:{}", "issn": "filter=issn:{}"}
OPENALEX_FIELDS = {**OPENALEX_OLD_FIELDS, "phrase": '"{}"', "max_length": "1500"}
ALL_OPERATORS = ["AND", "OR", "NOT"]


def update_seed(apps, name, previous, updated):
    syntax = apps.get_model("platforms", "ValidSintaxis")
    keys = ("booleans", "parenthesis", "fields")
    syntax.objects.filter(name__iexact=name, deleted_at__isnull=True,
                          **dict(zip(keys, previous))).update(**dict(zip(keys, updated)))


def forwards(apps, schema_editor):
    update_seed(apps, "DOAJ search", (["AND", "OR"], False, DOAJ_OLD_FIELDS), (ALL_OPERATORS, True, DOAJ_FIELDS))
    update_seed(apps, "OpenAlex API", (ALL_OPERATORS, True, OPENALEX_OLD_FIELDS), (ALL_OPERATORS, True, OPENALEX_FIELDS))


def backwards(apps, schema_editor):
    update_seed(apps, "DOAJ search", (ALL_OPERATORS, True, DOAJ_FIELDS), (["AND", "OR"], False, DOAJ_OLD_FIELDS))
    update_seed(apps, "OpenAlex API", (ALL_OPERATORS, True, OPENALEX_FIELDS), (ALL_OPERATORS, True, OPENALEX_OLD_FIELDS))


class Migration(migrations.Migration):
    dependencies = [("platforms", "0018_publish_delivery_catalog")]
    operations = [migrations.RunPython(forwards, backwards)]
