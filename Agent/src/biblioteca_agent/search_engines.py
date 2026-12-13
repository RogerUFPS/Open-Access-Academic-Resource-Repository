"""Sintaxis de consulta avanzada, independiente de las relaciones del catálogo."""
import re

from .boolean_query import BOOLEAN_OPERATORS, format_boolean, parse_boolean
from .concept_map import GENERAL_CAPABILITIES, render_variants
from .interpretation import INDEX_NAMES
from .text import normalize_text


NAMES = {
    "scopus": "Scopus", "web of science": "Web of Science", "scielo": "SciELO",
    "pubmed": "PubMed", "google scholar": "Google Scholar", "doaj": "DOAJ", "openalex": "OpenAlex",
}
WRAPPERS = {"scopus": "TITLE-ABS-KEY({})", "web of science": "TS=({})"}
DESTINATIONS = re.compile(
    rf"\b(?:en|in|em|para|for|usando|using)\s+({INDEX_NAMES}(?:\s*(?:,|y\b|o\b|e\b|and\b|or\b)"
    rf"\s*(?:(?:en|in|em)\s+)?{INDEX_NAMES})*)\b"
)


def requested_engines(prompt):
    text = normalize_text(prompt)
    requested = [engine for match in DESTINATIONS.finditer(text)
                 for engine in re.findall(INDEX_NAMES, match[1])]
    leading = re.match(rf"^({INDEX_NAMES})\s*:", text)
    return tuple(dict.fromkeys([*([leading[1]] if leading else []), *requested]))[:3]


def render_engine(plan, engine):
    syntax = GENERAL_CAPABILITIES
    if engine == "google scholar":
        syntax = {**syntax, "parentesis": False,
                  "operadores": {"AND": True, "OR": False, "NOT": False}}
    elif engine in {"pubmed", "web of science", "openalex"}:
        syntax = {**syntax, "operador_exclusion": " NOT "}
    variants, omitted = render_variants(plan, syntax, platform=True)
    if omitted:
        return []
    results = []
    for kind, chain in variants:
        tokens = parse_boolean(chain)
        # Una expresión original con operadores mixtos sin agrupar puede tener
        # precedencia distinta en Scopus o en PubMed: conservarla en general.
        if kind == "original" and engine in {"scopus", "pubmed"} and (
                "OR" in tokens and any(operator in tokens for operator in ("AND", "NOT"))):
            continue
        if kind == "original" and engine == "scopus" and "NOT" in tokens and (
                tokens.count("NOT") != 1 or tokens[-3:-1] != ("AND", "NOT")):
            continue
        if kind == "original" and engine in {"pubmed", "web of science", "openalex"}:
            tokens = tuple(token for index, token in enumerate(tokens)
                           if not (token == "AND" and tokens[index + 1:index + 2] == ("NOT",)))
            chain = format_boolean(tokens)
        if engine == "pubmed":
            # PubMed aplica los operadores de izquierda a derecha y el tag
            # de título/resumen corresponde a cada operando.
            chain = format_boolean([token if token in (*BOOLEAN_OPERATORS, "(", ")") else f"{token}[tiab]"
                                    for token in parse_boolean(chain)])
        elif engine == "google scholar":
            chain = format_boolean([token for token in tokens if token != "AND"])
        if engine in WRAPPERS:
            chain = WRAPPERS[engine].format(chain)
        if engine != "openalex" or len(chain) <= 1500:
            results.append((kind, chain))
    return results
