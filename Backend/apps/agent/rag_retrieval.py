"""Recuperación supervisada: E5 compartido y vecinos exactos en PostgreSQL."""
import json
import logging
import math

import httpx
from django.conf import settings
from django.db.models import F
from pgvector.django import CosineDistance

from .rag_dependencies import dependency_issues
from .rag_models import RagEmbedding, RagRevision

logger = logging.getLogger(__name__)
MODEL = "intfloat/multilingual-e5-small"
REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
RECIPE = "passage-message-context-v1"
MODEL_REVISION = f"{REVISION}:{RECIPE}"
MODEL_ID = f"{MODEL}@{MODEL_REVISION}"


def passage(revision):
    # La respuesta y la guía no dominan la similitud del mensaje del usuario.
    # Su modificación sigue invalidando el embedding mediante content_hash.
    return revision.user_message.strip() + ("\nContext: " + json.dumps(
        revision.context, ensure_ascii=False, sort_keys=True, separators=(",", ":")) if revision.context else "")


def encode(texts, kind, *, timeout=None):
    headers = {"X-API-Key": settings.AGENT_SERVICE_API_KEY} if settings.AGENT_SERVICE_API_KEY else {}
    with httpx.Client(trust_env=False, follow_redirects=False,
                      timeout=httpx.Timeout(timeout or settings.RAG_QUERY_TIMEOUT_SECONDS, connect=2)) as client:
        response = client.post(settings.RAG_ENCODER_URL.rstrip("/") + "/v1/encode",
                               json={"texts": texts, "kind": kind}, headers=headers)
        response.raise_for_status()
        data = response.json()
    if data.get("model_id") != MODEL_ID or data.get("dimensions") != 384:
        raise ValueError("El codificador no corresponde al perfil de embeddings.")
    vectors = data.get("vectors")
    if not isinstance(vectors, list) or len(vectors) != len(texts):
        raise ValueError("Cantidad de vectores incorrecta.")
    for vector in vectors:
        if (not isinstance(vector, list) or len(vector) != 384
                or any(type(x) not in (int, float) or not math.isfinite(x) for x in vector)
                or not 0.999 < sum(x*x for x in vector) < 1.001):
            raise ValueError("Vector no normalizado o inválido.")
    return vectors


def eligible_embeddings(stage=None):
    queryset = RagEmbedding.objects.filter(
        model_name=MODEL, model_revision=MODEL_REVISION,
        input_hash=F("revision__content_hash"), revision__review_status="approved",
        revision__example__status="approved", revision__example__active_revision_id=F("revision_id"),
    )
    return queryset.filter(revision__stage=stage) if stage else queryset


def index_revision(revision_id):
    revision = RagRevision.objects.select_related("example").prefetch_related("dependencies").get(pk=revision_id)
    if (revision.review_status != "approved" or revision.example.status != "approved"
            or revision.example.active_revision_id != revision.pk
            or revision.calculate_hash() != revision.content_hash or dependency_issues([revision])):
        return False
    if eligible_embeddings().filter(revision=revision).exists():
        return False
    vector = encode([passage(revision)], "passage", timeout=settings.RAG_INDEX_TIMEOUT_SECONDS)[0]
    # Si cambió el estado durante el cálculo, no activar ni recuperar el ejemplo.
    if not RagRevision.objects.filter(pk=revision.pk, example__status="approved",
                                      example__active_revision_id=revision.pk).exists():
        return False
    RagEmbedding.objects.update_or_create(revision=revision, model_name=MODEL, model_revision=MODEL_REVISION,
                                         defaults={"input_hash": revision.content_hash, "vector": vector})
    return True


def pending_revisions(limit=32, after_id=0):
    return RagRevision.objects.filter(pk__gt=after_id, review_status="approved", example__status="approved",
        example__active_revision_id=F("pk")).exclude(
            pk__in=eligible_embeddings().values("revision_id")).order_by("pk").values_list("pk", flat=True)[:limit]


def _select_stage_examples(candidates, issues):
    results, seen, remaining, best = [], set(), 4000, None
    for row in candidates:
        revision = row.revision
        if revision.pk in issues or revision.content_hash in seen or revision.calculate_hash() != revision.content_hash:
            continue
        similarity = 1-float(row.distance)
        if best is not None and best-similarity > settings.RAG_MAX_SIMILARITY_GAP:
            break  # Los siguientes vecinos, ordenados por distancia, son aún más débiles.
        item = {"id": str(revision.example_id), "revision_id": revision.pk,
            "stage": revision.stage, "scope": revision.scope, "language": revision.language,
            "prompt": revision.user_message, "context": revision.context,
            "respuesta": revision.expected_response, "notas": revision.guidance,
            "similarity": round(similarity, 6)}
        size = len(json.dumps(item, ensure_ascii=False))
        if size > remaining:
            continue  # No recortar una guía y perder sus condiciones/negaciones.
        if best is None:
            best = similarity
        remaining -= size
        seen.add(revision.content_hash)
        results.append(item)
        if len(results) == 3:
            break
    return results


def retrieve_examples(query, *, stage=RagRevision.Stage.CLARIFICATION):
    """Recupera una fase; con stage=None comparte el embedding entre todas."""
    if not settings.RAG_ENABLED or not query.strip():
        return []
    if stage is not None and stage not in RagRevision.Stage.values:
        return []
    try:
        queryset = eligible_embeddings(stage)
        if not queryset.exists():
            return []  # No cargar E5 para un catálogo sin ejemplos aprobados/indexados.
        vector = encode([query], "query")[0]
        ranked = queryset.annotate(distance=CosineDistance("vector", vector)).filter(
            distance__lte=1-settings.RAG_MIN_SIMILARITY).order_by("distance", "revision_id").select_related(
                "revision", "revision__example").prefetch_related("revision__dependencies")
        groups = (
            [list(ranked.filter(revision__stage=phase)[:32]) for phase in RagRevision.Stage.values]
            if stage is None else [list(ranked[:32])]
        )
        candidates = [row for group in groups for row in group]
        issues = dependency_issues([row.revision for row in candidates])
        results = [item for group in groups for item in _select_stage_examples(group, issues)]
        current = dict(RagRevision.objects.filter(
            pk__in=[item["revision_id"] for item in results], review_status="approved",
            example__status="approved", example__active_revision_id=F("pk"),
        ).values_list("pk", "content_hash"))
        expected = {row.revision_id: row.input_hash for row in candidates}
        return [item for item in results if current.get(item["revision_id"]) == expected[item["revision_id"]]]
    except Exception as exc:
        # La recuperación es auxiliar: un fallo no convierte una consulta clara
        # en error. No escribir mensajes, credenciales ni contexto del chat en logs.
        logger.warning("RAG no disponible (%s); se continúa sin ejemplos.", type(exc).__name__)
        return []
