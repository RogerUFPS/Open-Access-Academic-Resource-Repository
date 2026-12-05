from django.core.management.base import BaseCommand, CommandError

from apps.agent.rag_retrieval import index_revision, pending_revisions


class Command(BaseCommand):
    help = "Calcula embeddings de revisiones aprobadas y activas. Nunca aprueba ejemplos."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        indexed = failed = 0
        for revision_id in list(pending_revisions(max(1, min(options["limit"], 1000)))):
            try:
                indexed += int(index_revision(revision_id))
            except Exception as exc:
                failed += 1
                self.stderr.write(f"Revisión {revision_id}: pendiente ({type(exc).__name__}).")
        self.stdout.write(f"Embeddings nuevos: {indexed}; fallidos: {failed}.")
        if failed:
            raise CommandError("Quedan revisiones sin indexar; compruebe el codificador y el límite de texto.")
