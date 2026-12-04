"""Suspensión selectiva transaccional, también para bulk_update y SQL directo."""
from django.db import migrations, models


# Congelado en la migración: no importar listas mutables del runtime.
WATCH = {
    "program": ("catalog.AcademicProgram", "name"),
    "area": ("catalog.KnowledgeArea", "name"),
    "journal": ("journal.Journal", "issn,title,publication_date,editorial_id,active"),
    "platform": ("platforms.Platform", "name,valid_sintaxis_id,status"),
    "syntax": ("platforms.ValidSintaxis", "name,booleans,parenthesis,fields"),
    "language": ("catalog.Language", "abbreviation,name"),
    "country": ("catalog.Country", "abbreviation,name"),
    "material_type": ("catalog.MaterialType", "name"),
    "editorial": ("catalog.Editorial", "name"),
    "institution": ("catalog.Institution", "name"),
    "program_area": ("catalog.SharedAcademicProgramKnowledgeArea", "academic_program_id,knowledge_area_id"),
    "journal_program": ("journal.SharedJournalAcademicProgram", "journal_id,academic_program_id"),
    "journal_area": ("journal.SharedJournalKnowledgeArea", "journal_id,knowledge_area_id"),
    "journal_platform": ("journal.SharedJournalPlatform", "journal_id,platform_id,start_period,finish_period,has_full_text"),
    "journal_language": ("journal.SharedJournalLanguage", "journal_id,language_id"),
    "journal_material_type": ("journal.SharedJournalMaterialType", "journal_id,material_type_id"),
    "platform_language": ("platforms.SharedPlatformLanguage", "platform_id,language_id"),
}


FUNCTION_SQL = """
CREATE FUNCTION agent_suspend_rag_dependencies() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    before_data jsonb := to_jsonb(OLD);
    after_data jsonb;
    column_name text;
    changed boolean := TG_OP = 'DELETE';
    explanation text;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        after_data := to_jsonb(NEW);
        changed := (before_data->>'deleted_at' IS NULL) IS DISTINCT FROM (after_data->>'deleted_at' IS NULL);
        IF TG_ARGV[0] = 'journal' THEN
            changed := changed OR ((before_data->>'validated_at' IS NULL) IS DISTINCT FROM (after_data->>'validated_at' IS NULL));
        END IF;
        FOREACH column_name IN ARRAY string_to_array(TG_ARGV[1], ',') LOOP
            changed := changed OR ((before_data->column_name) IS DISTINCT FROM (after_data->column_name));
        END LOOP;
    END IF;
    IF NOT changed THEN RETURN NULL; END IF;
    explanation := 'Cambió una dependencia del catálogo: ' || TG_ARGV[0] || ':' || OLD.id::text
                   || ' (' || TG_OP || '). Requiere revisión humana.';
    WITH suspended AS (
        UPDATE agent_ragexample e
           SET status = 'suspended', review_reason = explanation, updated_at = CURRENT_TIMESTAMP
         WHERE e.status = 'approved' AND EXISTS (
             SELECT 1 FROM agent_ragdependency d
              WHERE d.revision_id = e.active_revision_id
                AND d.kind = TG_ARGV[0] AND d.object_id = OLD.id
         )
        RETURNING e.id, e.active_revision_id
    )
    INSERT INTO agent_ragreviewevent (example_id, revision_id, action, actor_id, reason, created_at)
    SELECT id, active_revision_id, 'suspended', NULL, explanation, CURRENT_TIMESTAMP FROM suspended;
    RETURN NULL;
END;
$$;
"""


def install(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute(FUNCTION_SQL)
    quote = schema_editor.quote_name
    for kind, (label, fields) in WATCH.items():
        table = quote(apps.get_model(label)._meta.db_table)
        trigger = quote("agent_rag_watch_" + kind)
        schema_editor.execute(f"CREATE TRIGGER {trigger} AFTER UPDATE OR DELETE ON {table} "
                              f"FOR EACH ROW EXECUTE FUNCTION agent_suspend_rag_dependencies('{kind}', '{fields}')")


def remove(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    quote = schema_editor.quote_name
    for kind, (label, fields) in WATCH.items():
        table = quote(apps.get_model(label)._meta.db_table)
        schema_editor.execute(f"DROP TRIGGER IF EXISTS {quote('agent_rag_watch_' + kind)} ON {table}")
    schema_editor.execute("DROP FUNCTION IF EXISTS agent_suspend_rag_dependencies()")


def suspend_legacy(apps, schema_editor):
    Example = apps.get_model("agent", "RagExample")
    Event = apps.get_model("agent", "RagReviewEvent")
    alias = schema_editor.connection.alias
    legacy = Example.objects.using(alias).filter(status="approved", active_revision__scope="catalog").filter(
        models.Q(active_revision__dependencies__source_hash="")
        | models.Q(active_revision__dependencies__isnull=True),
    ).distinct()
    for example in legacy:
        reason = "Dependencias anteriores al seguimiento de cambios; requiere confirmación humana."
        Example.objects.using(alias).filter(pk=example.pk).update(status="suspended", review_reason=reason)
        Event.objects.using(alias).create(example_id=example.pk, revision_id=example.active_revision_id,
                                          action="suspended", reason=reason)


class Migration(migrations.Migration):
    dependencies = [
        ("agent", "0005_rag_dependency_snapshots"),
        ("harvesting", "0014_seed_program_journals"),
    ]
    operations = [
        migrations.RunPython(suspend_legacy, migrations.RunPython.noop),
        migrations.RunPython(install, remove),
    ]
