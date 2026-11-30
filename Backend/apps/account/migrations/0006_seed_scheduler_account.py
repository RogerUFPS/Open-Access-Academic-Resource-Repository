from django.contrib.auth.hashers import make_password
from django.db import migrations


def seed_scheduler_account(apps, schema_editor):
    User = apps.get_model("account", "User")
    users = User.objects.using(schema_editor.connection.alias)
    # The system account must already exist before adding another seed user.
    system = users.get(code=0)
    users.get_or_create(
        code=-1,
        defaults={
            "email": "scheduler@local.dev",
            "full_name": "Scheduler",
            "password": make_password(None),
            "is_active": True,
            "is_superadmin": False,
            "created_by_id": system.pk,
            "permissions": {
                "platforms": {"platforms": {"check_link": True}},
                "harvesting": {"schedules": {"run_due": True}},
            },
        },
    )


class Migration(migrations.Migration):
    dependencies = [
        ("account", "0005_single_superadmin_handoff"),
        ("catalog", "0005_seed_ufps_catalog"),
    ]

    operations = [
        # Keep the identity on rollback: audit records may reference it.
        migrations.RunPython(seed_scheduler_account, migrations.RunPython.noop),
    ]
