from django.db import migrations

from apps.agent.migration_operations import EnsureVectorExtension


class Migration(migrations.Migration):
    dependencies = [("agent", "0002_small_models")]
    operations = [EnsureVectorExtension()]
