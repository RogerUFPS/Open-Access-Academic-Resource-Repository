import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.utils import NotSupportedError
from django.test import SimpleTestCase, TransactionTestCase
from django.utils import timezone

from apps.core.testing import SuperadminEventsFlushMixin
from apps.agent.migration_operations import EnsureVectorExtension


class VectorAvailabilityTests(SimpleTestCase):
    def test_server_without_pgvector_fails_with_actionable_message(self):
        cursor = MagicMock()
        cursor.__enter__.return_value.fetchone.return_value = (False,)
        schema_editor = SimpleNamespace(connection=SimpleNamespace(
            vendor="postgresql", cursor=MagicMock(return_value=cursor),
        ))
        with self.assertRaisesMessage(NotSupportedError, "pgvector no está instalado"):
            EnsureVectorExtension().database_forwards("agent", schema_editor, None, None)


class RagMigrationTests(SuperadminEventsFlushMixin, TransactionTestCase):
    """Solo la base de pruebas: simular una instalación anterior con datos."""

    def test_existing_catalog_and_chat_survive_forward_migration(self):
        executor = MigrationExecutor(connection)
        leaves = executor.loader.graph.leaf_nodes()
        previous = [("agent", "0002_small_models")]
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(leaves))
        executor.migrate(previous)
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")
                self.assertTrue(cursor.fetchone()[0])  # Revertir el módulo no elimina pgvector.
        # Una migración de otra app puede depender de agent y revertirse junto
        # con ella: representar el esquema realmente aplicado, no sus hojas.
        loader = MigrationExecutor(connection).loader
        state = loader.project_state(list(loader.applied_migrations))
        User = state.apps.get_model("account", "User")
        Program = state.apps.get_model("catalog", "AcademicProgram")
        Journal = state.apps.get_model("journal", "Journal")
        Link = state.apps.get_model("journal", "SharedJournalAcademicProgram")
        Conversation = state.apps.get_model("agent", "Conversation")
        Turn = state.apps.get_model("agent", "ChatTurn")
        user = User.objects.create(email="migration-rag@example.com", permissions={"agent": {"models": {"view": True}}})
        program = Program.objects.create(name="Programa previo RAG", created_by_id=user.pk)
        journal = Journal.objects.create(title="Revista previa RAG", issn="9999-0002", created_by_id=user.pk)
        link = Link.objects.create(journal_id=journal.pk, academic_program_id=program.pk, created_by_id=user.pk)
        conversation = Conversation.objects.create(access_digest="a" * 64)
        turn = Turn.objects.create(conversation_id=conversation.pk, client_message_id=uuid.uuid4(), sequence=1,
                                   prompt="Consulta histórica", prompt_key="b" * 64, model_name="llama", status="completed")
        MigrationExecutor(connection).migrate(leaves)
        from apps.agent.models import ChatTurn, RagExample
        self.assertEqual(Program.objects.get(pk=program.pk).name, "Programa previo RAG")
        self.assertEqual(Journal.objects.get(pk=journal.pk).title, "Revista previa RAG")
        self.assertEqual(Link.objects.get(pk=link.pk).academic_program_id, program.pk)
        self.assertEqual(ChatTurn.objects.get(pk=turn.pk).model_name, "llama")
        self.assertEqual(User.objects.get(pk=user.pk).permissions, {"agent": {"models": {"view": True}}})
        self.assertEqual(RagExample.objects.count(), 0)  # El corpus se importa fuera de las migraciones.
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
                self.assertIsNotNone(cursor.fetchone())
                cursor.execute("SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
                               "WHERE attrelid = 'agent_ragembedding'::regclass AND attname = 'vector'")
                self.assertEqual(cursor.fetchone()[0], "vector(384)")

    def test_legacy_approvals_and_vectors_survive_dependency_tracking_upgrade(self):
        executor = MigrationExecutor(connection)
        leaves = executor.loader.graph.leaf_nodes()
        previous = [("agent", "0004_rag_schema")]
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(leaves))
        executor.migrate(previous)
        loader = MigrationExecutor(connection).loader
        state = loader.project_state(list(loader.applied_migrations))
        User = state.apps.get_model("account", "User")
        # TransactionTestCase vacía las semillas entre ambos casos.
        User.objects.get_or_create(code=0, defaults={"email": "migration-system@example.com"})
        Example = state.apps.get_model("agent", "RagExample")
        Revision = state.apps.get_model("agent", "RagRevision")
        Dependency = state.apps.get_model("agent", "RagDependency")
        Embedding = state.apps.get_model("agent", "RagEmbedding")
        Program = state.apps.get_model("catalog", "AcademicProgram")
        user = User.objects.create(email="legacy-reviewer@example.com")
        example = Example.objects.create(key="legacy-catalog", created_by=user)
        revision = Revision.objects.create(
            example=example, number=1, stage="clarification", scope="catalog", language="es",
            user_message="Mensaje histórico", expected_response={"pregunta": "¿Cuál es el tema?"},
            guidance="Guía histórica", content_hash="a" * 64, review_status="approved",
            proposed_by=user, approved_by=user, approved_at=timezone.now(),
        )
        for name in ("Programa anterior uno", "Programa anterior dos"):
            program = Program.objects.create(name=name, created_by=user)
            # El esquema anterior permitía claves de origen repetidas.
            Dependency.objects.create(revision=revision, kind="program", object_id=program.pk, source_key="old-source")
        vector = Embedding.objects.create(revision=revision, model_revision="old-model-revision",
                                          input_hash=revision.content_hash, vector=[1.0] + [0.0] * 383)
        example.status, example.active_revision = "approved", revision
        example.save()
        MigrationExecutor(connection).migrate(leaves)
        from apps.agent.models import RagEmbedding, RagExample, RagRevision
        migrated = RagExample.objects.get(pk=example.pk)
        self.assertEqual(migrated.status, "suspended")
        self.assertEqual(migrated.active_revision_id, revision.pk)
        preserved = RagRevision.objects.get(pk=revision.pk)
        self.assertEqual(preserved.guidance, "Guía histórica")
        self.assertEqual(preserved.approved_by_id, user.pk)
        self.assertEqual(preserved.dependencies.count(), 2)
        embedding = RagEmbedding.objects.get(pk=vector.pk)
        self.assertEqual(len(embedding.vector), 384)
        self.assertEqual(embedding.model_revision, "old-model-revision")
        self.assertTrue(migrated.review_events.filter(action="suspended", actor__isnull=True).exists())
