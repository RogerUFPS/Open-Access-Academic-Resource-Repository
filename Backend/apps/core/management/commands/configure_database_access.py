from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from psycopg import sql


class Command(BaseCommand):
    help = "Concede a los roles locales acceso a las tablas del despliegue."

    @transaction.atomic
    def handle(self, *args, **options):
        if connection.vendor != "postgresql":
            raise CommandError("Los roles locales requieren PostgreSQL.")

        audit_tables = {"auditlog_logentry", "account_superadminauditevent"}
        tables = sorted({
            model._meta.db_table
            for model in apps.get_models(include_auto_created=True)
            if model._meta.can_migrate(connection)
        })
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(726213, 1)")
            for table in tables:
                identifier = sql.Identifier("public", table)
                privileges = "SELECT, INSERT" if table in audit_tables else "SELECT, INSERT, UPDATE, DELETE"
                cursor.execute(sql.SQL(
                    "REVOKE ALL ON TABLE {table} FROM biblioteca_runtime, biblioteca_audit; "
                    "GRANT {privileges} ON TABLE {table} TO biblioteca_runtime"
                ).format(table=identifier, privileges=sql.SQL(privileges)))
            cursor.execute("""
                GRANT SELECT ON public.account_superadminauditevent TO biblioteca_audit;
                GRANT SELECT, DELETE ON public.auditlog_logentry TO biblioteca_audit;
                GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO biblioteca_runtime
            """)
