"""Extracción conservadora de grupos literales antes de planificar variantes.

La salida final por plataforma corresponde a query_planning.render_plan.
"""
import re

from .text import normalize_text, query_text


def build_topic_query(topic, concepts, keywords, syntax, destinations=()):
    topic = query_text(topic)
    # No convertir negaciones ni alternativas en intersecciones obligatorias.
    # Las exclusiones temáticas conservan su frase: NOT podría excluir artículos
    # que mencionan precisamente aquello cuya ausencia se investiga.
    if re.search(r'\b(?:sin|no|not|without|excepto|except)\b', topic):
        return topic
    alternatives = re.split(r'\s+(?:o|or|ou)\s+', topic)
    if len(alternatives) > 1:
        if syntax['operadores'].get('OR') and syntax.get('parentesis') and not re.search(r'\b(?:y|and|e)\b', topic):
            return '(' + ' OR '.join(alternatives) + ')'
        return topic
    groups = []
    for concept in concepts:
        candidate = query_text(concept)
        if not candidate:
            continue
        match = re.search(r'(?<!\w)' + re.escape(candidate.replace('ñ', 'n')) + r'(?!\w)', topic.replace('ñ', 'n'))
        if match and match.group():
            groups.append(topic[match.start():match.end()])
    groups = list(dict.fromkeys(groups))
    # Eliminar conceptos contenidos, sin confundir substrings de palabras.
    groups = [g for g in groups if not any(g != other and re.search(r"(?<!\w)" + re.escape(g) + r"(?!\w)", other) for other in groups)]
    # El clasificador no puede añadir conceptos ni perder palabras temáticas.
    noise = set("de del la el las los en para por y e con sobre al a un una and or in for of the with on e ou em o".split())
    tokens = set(topic.split()) - noise
    represented = set(" ".join(groups).split())
    if not groups or any(not set(g.split()) <= set(topic.split()) for g in groups):
        groups = [topic]
    elif not tokens <= represented or len(groups) > 1:
        # El modelo puede omitir modificadores como 'efectividad' o 'prevenir'.
        # Recuperarlos del tema, no de títulos ni de sinónimos generados.
        spans = [re.search(r"(?<!\w)" + re.escape(g) + r"(?!\w)", topic) for g in groups]
        if any(span is None for span in spans):
            groups = [topic]
        else:
            ordered = sorted(spans, key=lambda span: span.start())
            recovered, end = [], 0
            for span in ordered:
                if span.start() < end:
                    recovered = []
                    break
                gap = topic[end:span.start()].strip()
                if recovered and gap in {'', 'de', 'del', 'of', 'do', 'da', 'dos', 'das'}:
                    recovered[-1] = " ".join(part for part in (recovered[-1], gap, span.group()) if part)
                else:
                    recovered.append((gap + " " if set(gap.split()) - noise else "") + span.group())
                end = span.end()
            tail = topic[end:].strip()
            if recovered and set(tail.split()) - noise:
                recovered[-1] += " " + tail
            groups = recovered if recovered and tokens <= set(" ".join(recovered).split()) else [topic]
    # YAKE prioriza grupos completos; nunca añade términos de otras revistas.
    scores = {query_text(k["termino"]): k["relevancia"] for k in keywords if k["origen"] == "prompt"}
    groups.sort(key=lambda g: -max((score for term, score in scores.items() if term in g), default=0))
    if not syntax["operadores"].get("AND"):
        return topic
    query = " AND ".join(groups)
    if not query.strip() or query.endswith(" AND"):
        raise ValueError("Cadena temática inválida")
    return query
