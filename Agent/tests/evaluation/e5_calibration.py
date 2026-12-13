"""Mide E5 sobre pares etiquetados; no modifica umbrales de producción."""
import asyncio
import json
from collections import defaultdict
from statistics import median

from biblioteca_agent.term_similarity import similarities


# Cada columna mantiene el significado anotado respecto de la primera.
# El dominio de reserva completo queda fuera del barrido de umbrales.
ROWS = (
    ("energía solar", "energía del sol", "energía renovable", "energía solar fotovoltaica", "radiación solar", "solar energy"),
    ("adultos mayores", "personas mayores", "personas", "mayores de 80 años", "envejecimiento", "older adults"),
    ("agua dulce", "agua no salada", "agua", "agua dulce superficial", "agua potable", "freshwater"),
    ("cáncer de mama", "neoplasia maligna mamaria", "cáncer", "cáncer de mama triple negativo", "mamografía", "breast cancer"),
    ("artificial intelligence", "AI", "computing", "generative artificial intelligence", "automation", "inteligencia artificial"),
    ("primary care", "primary health care", "health care", "pediatric primary care", "referral", "atenção primária"),
    ("board of directors", "corporate board", "governing body", "nonprofit board of directors", "financial advice", "junta directiva"),
    ("urban agriculture", "urban farming", "agriculture", "urban vegetable farming", "food security", "agricultura urbana"),
    ("mudança climática", "alteração climática", "mudança ambiental", "mudança climática antropogênica", "emissões de carbono", "climate change"),
    ("perda auditiva", "deficiência auditiva", "deficiência", "perda auditiva unilateral", "aparelho auditivo", "hearing loss"),
    ("educação infantil", "ensino infantil", "educação", "educação infantil em creche", "brincadeira", "early childhood education"),
    ("biodiversidade marinha", "diversidade biológica marinha", "biodiversidade", "diversidade de peixes marinhos", "conservação marinha", "marine biodiversity"),
)
UNRELATED = ("sistemas de escritura", "tarifas de transporte", "escultura medieval")
KINDS = ("equivalente", "hiperonimo", "hiponimo", "relacionado", "traduccion")


def pairs():
    for index, (anchor, *others) in enumerate(ROWS):
        group = "reserva" if index % 4 == 3 else "desarrollo"
        language = ("es", "en", "pt")[index // 4]
        for kind, target in zip(KINDS, others):
            yield group, language, anchor, target, kind
            # Both directions are recorded; role changes for taxonomic pairs.
            opposite = {"hiperonimo": "hiponimo", "hiponimo": "hiperonimo"}
            yield group, language, target, anchor, opposite.get(kind, kind)
        for target in UNRELATED:
            yield group, language, anchor, target, "no_relacionado"


async def run():
    corpus = list(pairs())
    scores = await similarities([(a, b) for _, _, a, b, _ in corpus])
    if scores is None:
        print(json.dumps({"error": "E5 no disponible", "pares": len(corpus)}))
        return 1
    rows = defaultdict(list)
    for (group, language, anchor, term, kind), cosine in zip(corpus, scores):
        rows[group, kind].append(cosine)
        print(json.dumps({"grupo": group, "idioma_del_ancla_base": language, "ancla": anchor,
                          "termino": term, "clase": kind, "coseno": cosine}, ensure_ascii=False))
    development = {kind: values for (group, kind), values in rows.items() if group == "desarrollo"}
    for (group, kind), values in sorted(rows.items()):
        print(json.dumps({"grupo": group, "clase": kind, "n": len(values), "min": min(values),
                          "mediana": median(values), "max": max(values)}))
    for kind in ("equivalente", "traduccion"):
        negatives = [score for category in ("hiperonimo", "hiponimo", "relacionado", "no_relacionado")
                     for score in development[category]]
        _, threshold = max((
            sum(score >= t for score in development[kind]) / len(development[kind]) -
            sum(score >= t for score in negatives) / len(negatives), t)
            for t in sorted(set(development[kind] + negatives)))
        holdout = rows["reserva", kind]
        holdout_negatives = [score for category in ("hiperonimo", "hiponimo", "relacionado", "no_relacionado")
                             for score in rows["reserva", category]]
        print(json.dumps({"clase": kind, "umbral_exploratorio": threshold,
                          "sensibilidad_reserva": sum(x >= threshold for x in holdout) / len(holdout),
                          "falsos_positivos_reserva": sum(x >= threshold for x in holdout_negatives) / len(holdout_negatives)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
