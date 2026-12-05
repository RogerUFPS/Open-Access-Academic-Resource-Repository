from django.db.utils import NotSupportedError
from pgvector.django import VectorExtension


class EnsureVectorExtension(VectorExtension):
    """No eliminar una extensión compartida al revertir solo el módulo RAG."""

    def __init__(self, hints=None):
        super().__init__()
        # Django 6.1 consulta hints incluso si VectorExtension (0.4.1)
        # inicializa únicamente el nombre de la extensión.
        self.hints = hints or {}

    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        if schema_editor.connection.vendor == "postgresql":
            with schema_editor.connection.cursor() as cursor:
                cursor.execute("SELECT EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'vector')")
                if not cursor.fetchone()[0]:
                    raise NotSupportedError(
                        "pgvector no está instalado en el servidor PostgreSQL. "
                        "Use la imagen local Postgres/Dockerfile o habilite la extensión "
                        "con el proveedor antes de ejecutar las migraciones del RAG."
                    )
        super().database_forwards(app_label, schema_editor, from_state, to_state)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        # La extensión puede pertenecer a otros módulos y bases administradas.
        pass
