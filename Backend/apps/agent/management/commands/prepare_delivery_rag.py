import time

import httpx
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import F

from apps.agent.delivery import load_delivery
from apps.agent.rag_dependencies import dependency_issues
from apps.agent.rag_models import RagRevision
from apps.agent.rag_retrieval import MODEL_ID, eligible_embeddings, index_revision


class Command(BaseCommand):
    help = "Importar el corpus autorizado de entrega e indexarlo antes de servir el agente."

    def add_arguments(self, parser):
        parser.add_argument("--no-index", action="store_true", help="Solo importar, para mantenimiento sin codificador.")
        parser.add_argument("--timeout", type=float, default=None, help="Espera máxima de preparación del codificador.")

    def handle(self, *args, **options):
        result = load_delivery()
        self.stdout.write(f"Entrega RAG: {result['approved']} aprobados; {result['preserved']} conservados; "
                          f"{len(result['unavailable'])} pendientes por dependencias.")
        for key, error in result["unavailable"]:
            self.stderr.write(f"{key}: no importado ({error}); requiere revisión del catálogo.")
        if options["no_index"] or not settings.RAG_ENABLED:
            self.stdout.write("Indexación omitida explícitamente; el RAG no queda preparado hasta indexar.")
            return
        revisions = list(RagRevision.objects.filter(
            example__key__in=result["keys"], review_status="approved", example__status="approved",
            example__active_revision_id=F("pk"),
        ).exclude(pk__in=eligible_embeddings().values("revision_id")))
        issues = dependency_issues(revisions)
        revisions = [revision for revision in revisions if revision.pk not in issues]
        if not revisions:
            self.stdout.write("No hay revisiones de entrega pendientes de indexación.")
            return
        if not settings.AGENT_SERVICE_API_KEY.strip():
            raise CommandError("Configura AGENT_SERVICE_API_KEY con la clave de agent-embeddings.")
        timeout = options["timeout"] if options["timeout"] is not None else settings.RAG_BOOTSTRAP_TIMEOUT_SECONDS
        deadline = time.monotonic() + max(0, timeout)
        while True:
            try:
                with httpx.Client(trust_env=False, timeout=3) as client:
                    response = client.get(settings.RAG_ENCODER_URL.rstrip("/") + "/health")
                    response.raise_for_status()
                    health = response.json()
                if health.get("model_id") != MODEL_ID:
                    raise CommandError("El codificador no corresponde al modelo E5 configurado.")
                if health.get("ready") is True:
                    break
            except (httpx.HTTPError, ValueError):
                pass
            if time.monotonic() >= deadline:
                raise CommandError("E5 no está preparado. Revise agent-embeddings y reintente backend-init; "
                                   "los datos importados se conservan sin duplicarse.")
            time.sleep(min(2, max(0, deadline - time.monotonic())))
        indexed = 0
        for revision in revisions:
            try:
                indexed += int(index_revision(revision.pk))
            except Exception as exc:
                raise CommandError(f"Indexación pendiente ({type(exc).__name__}). "
                                   "Revise el codificador y reintente backend-init.") from exc
        self.stdout.write(f"Entrega RAG preparada: {indexed} embeddings nuevos.")
