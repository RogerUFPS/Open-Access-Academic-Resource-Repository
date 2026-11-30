import uuid

from django.db import migrations, models


CHOICES = [("qwen", "Qwen3-4B-Instruct-2507"), ("qwen3", "Qwen3-4B"), ("qwen35", "Qwen3.5-4B")]


def reset_retired_models(apps, schema_editor):
    state = apps.get_model("agent", "AgentState")
    # Los turnos históricos conservan el modelo con el que se ejecutaron.
    state.objects.using(schema_editor.connection.alias).filter(
        models.Q(active_model__in=["glm", "llama"]) | models.Q(pending_model__in=["glm", "llama"])
    ).update(active_model="qwen", pending_model="", phase="ready", source_drained=False,
             last_error="", requested_at=None, generation=uuid.uuid4())


class Migration(migrations.Migration):
    dependencies = [("agent", "0001_initial")]

    operations = [
        migrations.AlterField(model_name="agentstate", name="active_model",
                              field=models.CharField(choices=CHOICES, default="qwen", max_length=8)),
        migrations.AlterField(model_name="agentstate", name="pending_model",
                              field=models.CharField(blank=True, choices=CHOICES, max_length=8)),
        migrations.AlterField(model_name="chatturn", name="model_name",
                              field=models.CharField(choices=CHOICES, max_length=8)),
        migrations.RunPython(reset_retired_models, migrations.RunPython.noop),
    ]
