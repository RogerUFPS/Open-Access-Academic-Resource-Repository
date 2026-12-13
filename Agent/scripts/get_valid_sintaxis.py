#!/usr/bin/env python3
from biblioteca_agent.catalog import load_snapshot
from biblioteca_agent.cli import require_ids, run
from biblioteca_agent.boolean_query import BOOLEAN_OPERATORS


FIELD_KEYS = ("title", "author", "subject", "issn", "language", "year", "abstract", "keywords")


def _field(value):
    if not value:
        return {"identificador": None, "plantilla": None}
    # El backend solo garantiza un identificador. Una plantilla es utilizable
    # únicamente cuando el administrador almacenó explícitamente `{}`.
    return {
        "identificador": value,
        "plantilla": value if "{}" in value else None,
    }


def handler(args):
    requested = require_ids(args.get("plataformas"), "plataformas")
    data = load_snapshot()
    platforms = {item["id"]: item for item in data["plataformas"]}
    unknown = sorted(set(requested) - platforms.keys())
    if unknown:
        raise ValueError(f"Plataformas inexistentes: {unknown}")
    result = []
    for platform_id in requested:
        platform = platforms[platform_id]
        syntax = platform.get("valid_sintaxis") or {}
        declared = syntax.get("booleans")
        operators = (BOOLEAN_OPERATORS if declared is None
                     else {str(item).strip().upper() for item in declared})
        fields = syntax.get("fields") or {}
        max_length = fields.get("max_length", "")
        title, abstract = fields.get("title"), fields.get("abstract")
        scoped_exclusion = ("(" + title + " OR " + abstract + ")") if (
            fields.get("phrase") == '"{}"' and syntax.get("parenthesis") is True
            and "OR" in operators and title == "bibjson.title:{}" and abstract == "abstract:{}"
        ) else None
        result.append({
            "plataforma_id": platform_id,
            "configurada": bool(syntax),
            "operadores": {key: key in operators for key in BOOLEAN_OPERATORS},
            "parentesis": syntax.get("parenthesis") is not False,
            "campos": {key: _field(fields.get(key)) for key in FIELD_KEYS},
            "frase_exacta": '"{}"' if fields.get("phrase") == '"{}"' else None,
            "truncamiento": "{}*" if fields.get("truncation") == "{}*" else None,
            "exclusion_tematica": scoped_exclusion,
            "operador_exclusion": " NOT " if title == "search={}" and platform.get("nombre", "").casefold() == "openalex"
                                 else " AND NOT ",
            "caracteres_escape": None,
            "max_longitud": int(max_length) if isinstance(max_length, str) and max_length.isascii()
                            and max_length.isdecimal() and len(max_length) <= 4
                            and 0 < int(max_length) <= 8000 else None,
            "mayusculas_operadores": {"sensitive": True, "insensitive": False}.get(fields.get("boolean_case")),
            "idiomas": platform.get("idiomas", []),
            "idioma_principal": platform.get("idioma_principal"),
            "capacidades_no_modeladas": [
                "caracteres_escape"
            ],
        })
    return {"sintaxis": result}


if __name__ == "__main__":
    run(handler)
