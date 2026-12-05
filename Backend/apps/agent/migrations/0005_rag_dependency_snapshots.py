from django.conf import settings
from django.core.validators import RegexValidator
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("agent", "0004_rag_schema")]
    operations = [
        migrations.AddField("ragexample", "seed_source", models.CharField(blank=True, editable=False, max_length=80)),
        migrations.AddField("ragdependency", "source_hash", models.CharField(blank=True, max_length=64, validators=[
            RegexValidator(r"^[a-f0-9]{64}$", "Se requiere una huella SHA-256."),
        ])),
        migrations.AlterField("ragdependency", "object_id", models.PositiveBigIntegerField(blank=True, null=True)),
        migrations.RemoveConstraint("ragdependency", "rag_dependency_positive_id"),
        migrations.AddConstraint("ragdependency", models.CheckConstraint(
            condition=models.Q(object_id__isnull=True) | models.Q(object_id__gte=1), name="rag_dependency_positive_id",
        )),
        migrations.AlterField("ragreviewevent", "actor", models.ForeignKey(
            blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
            related_name="rag_review_events", to=settings.AUTH_USER_MODEL,
        )),
        migrations.AddField("ragreviewevent", "reason", models.TextField(blank=True)),
        migrations.AlterField("ragreviewevent", "action", models.CharField(max_length=16, choices=[
            ("proposed", "Propuesta"), ("approved", "Aprobación"), ("seeded", "Borrador inicial"),
            ("suspended", "Suspensión"), ("confirmed", "Confirmación humana"), ("retired", "Retirada"),
        ])),
    ]
