"""Cola de verificación de enlaces con prioridad y deduplicación.

- LinkCheckRun gana alcance (plataforma, revista, enlaces) y prioridad.
- LinkCheckQueueItem: un enlace pendiente a la vez (fuente de verdad de la cola).
- LinkCheckLog.check_batch → check_run (la procedencia se conserva).
- LinkCheckBatch se retira: los lotes de 50 se reemplazan por un mensaje por enlace.
- Las rondas sin terminar se cierran: la siguiente ronda automática las cubre.
"""

import django.db.models.deletion
from django.db import migrations, models
from django.utils import timezone

MODE_CHOICES = [
    ("all", "Total"),
    ("failed", "Reintentos (1–4 fallos)"),
    ("confirmed", "Caídas confirmadas"),
    ("platform", "Una plataforma"),
    ("journal", "Una revista"),
    ("links", "Enlaces seleccionados"),
]


def batch_to_run(apps, schema_editor):
    LinkCheckLog = apps.get_model("platforms", "LinkCheckLog")
    LinkCheckRun = apps.get_model("platforms", "LinkCheckRun")
    for log in LinkCheckLog.objects.filter(check_batch__isnull=False).select_related("check_batch"):
        LinkCheckLog.objects.filter(pk=log.pk).update(check_run_id=log.check_batch.run_id)
    LinkCheckRun.objects.filter(finished_at__isnull=True).update(finished_at=timezone.now())


class Migration(migrations.Migration):

    dependencies = [
        ("journal", "0005_journal_url_image_thumbnail"),
        ("platforms", "0016_doaj_openalex_all_languages"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="linkcheckrun",
            name="unique_active_link_check_run_per_mode",
        ),
        migrations.AlterField(
            model_name="linkcheckrun",
            name="mode",
            field=models.CharField(choices=MODE_CHOICES, max_length=10),
        ),
        migrations.AlterField(
            model_name="linkcheckrequest",
            name="mode",
            field=models.CharField(choices=MODE_CHOICES, max_length=10),
        ),
        migrations.AddField(
            model_name="linkcheckrun",
            name="priority",
            field=models.PositiveSmallIntegerField(
                default=1,
                help_text="Prioridad en la cola: 9 manual específica, 5 manual masiva, 1 automática.",
            ),
        ),
        migrations.AddField(
            model_name="linkcheckrun",
            name="platform",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.CASCADE,
                related_name="link_check_runs", to="platforms.platform",
                help_text="Alcance de una ronda 'platform'.",
            ),
        ),
        migrations.AddField(
            model_name="linkcheckrun",
            name="journal",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.CASCADE,
                related_name="link_check_runs", to="journal.journal",
                help_text="Alcance de una ronda 'journal'.",
            ),
        ),
        migrations.AddField(
            model_name="linkcheckrun",
            name="link_ids",
            field=models.JSONField(
                blank=True, default=list,
                help_text="Alcance de una ronda 'links': IDs de LinkCheckLog vigentes.",
            ),
        ),
        migrations.AddConstraint(
            model_name="linkcheckrun",
            constraint=models.UniqueConstraint(
                condition=(
                    models.Q(finished_at__isnull=True)
                    & models.Q(mode__in=["all", "failed", "confirmed"])
                ),
                fields=("mode",),
                name="unique_active_global_link_check_run",
            ),
        ),
        migrations.CreateModel(
            name="LinkCheckQueueItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("priority", models.PositiveSmallIntegerField()),
                ("requested_at", models.DateTimeField(auto_now_add=True)),
                ("claimed_at", models.DateTimeField(
                    blank=True, null=True,
                    help_text="Un worker lo está verificando desde este momento.",
                )),
                ("journal_platform", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.CASCADE,
                    related_name="+", to="journal.sharedjournalplatform",
                )),
                ("platform", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="+", to="platforms.platform",
                )),
                ("run", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="queue_items", to="platforms.linkcheckrun",
                )),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(journal_platform__isnull=True),
                        fields=("platform",), name="unique_queued_platform_link",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(journal_platform__isnull=False),
                        fields=("journal_platform",), name="unique_queued_journal_link",
                    ),
                ],
            },
        ),
        migrations.AddField(
            model_name="linkchecklog",
            name="check_run",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name="results", to="platforms.linkcheckrun",
            ),
        ),
        migrations.RunPython(batch_to_run, migrations.RunPython.noop),
        migrations.RemoveField(model_name="linkchecklog", name="check_batch"),
        migrations.DeleteModel(name="LinkCheckBatch"),
    ]
