from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("platforms", "0014_enrich_doaj_openalex_platforms"),
    ]

    operations = [
        migrations.AddField(
            model_name="linkchecklog",
            name="check_reason",
            field=models.CharField(
                blank=True,
                choices=[
                    ("incomplete_certificate", "Certificado incompleto (el navegador lo acepta)"),
                    ("http_error", "El servidor respondió con error"),
                    ("certificate_hostname", "Certificado no válido para este dominio"),
                    ("certificate_expired", "Certificado vencido"),
                    ("certificate_self_signed", "Certificado autofirmado"),
                    ("certificate_invalid", "Certificado no válido"),
                    ("connect_timeout", "El servidor no respondió a la conexión"),
                    ("read_timeout", "El servidor tardó demasiado en responder"),
                    ("dns_error", "El dominio no existe o no se pudo resolver"),
                    ("connection_error", "No se pudo conectar con el servidor"),
                    ("blocked_destination", "Destino no permitido (red privada o local)"),
                ],
                default="",
                help_text="Motivo del resultado de la comprobación (vacío si no hay observaciones).",
                max_length=32,
            ),
        ),
    ]
