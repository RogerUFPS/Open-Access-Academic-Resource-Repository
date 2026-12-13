"""Restricciones con evidencia y polaridad, independientes del proveedor de inferencia."""
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from .text import normalize_text

FILTER_ALIASES = {
    "es": ("espanol", "spanish", "espanhol"),
    "en": ("ingles", "english", "inglesa"),
    "pt": ("portugues", "portuguese"),
    "fr": ("frances", "french"),
    "de": ("aleman", "german"),
    "el": ("griego", "greek"),
    "la": ("latin", "latino"),
    "it": ("italiano", "italian"),
    "zh": ("chino", "chinese"),
    "ja": ("japones", "japanese"),
    "ru": ("ruso", "russian"),
    "articulo": ("articulo", "articulos", "article", "articles", "artigo", "artigos", "paper", "papers"),
    "tesis": ("tesis", "thesis", "dissertation", "teses"),
    "libro": ("libro", "libros", "book", "books", "livro"),
}


def aliases_for(value):
    canonical = normalize_text(value)
    if canonical in FILTER_ALIASES:
        return FILTER_ALIASES[canonical]
    for key in ("articulo", "tesis", "libro"):
        if canonical.startswith(key):
            return (canonical, *FILTER_ALIASES[key])
    return (canonical,)


class FilterClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: int
    valor: list[str] | str
    evidencia: str = Field(min_length=1)
    operador: Literal["incluir", "excluir"] = "incluir"


def extract_filters(prompt, definitions):
    """Extrae listas coordinadas y negación sin convertir exclusiones en inclusiones.

    El alcance semántico dudoso puede ser corregido por el clasificador mediante
    restricciones_tematicas; los valores siguen proviniendo del catálogo.
    """
    from .text import folded_text
    text = folded_text(prompt).replace('ñ', 'n')
    claims = []
    for definition in definitions:
        if definition['tipo'] == 'lista':
            matches = []
            for value in definition['valores_validos']:
                aliases = list(aliases_for(value))
                if definition['clave'] == 'idioma':
                    aliases.append(normalize_text(value))
                pattern = r'(?<!\w)(?:' + '|'.join(re.escape(a) for a in sorted(set(aliases), key=len, reverse=True)) + r')(?!\w)'
                matches.extend((m, value) for m in re.finditer(pattern, text))
            previous_end, previous_operator, codes_allowed = -1, 'incluir', False
            for match, value in sorted(matches, key=lambda row: row[0].start()):
                prefix = text[:match.start()]
                if (definition['clave'] == 'tipo_documento' and match.group() == 'tesis'
                        and re.search(r'\b(?:para|haciendo|preparando|escribiendo|redactando)\s+(?:una|mi)\s*$', prefix)):
                    continue
                coordinated = previous_end >= 0 and bool(re.fullmatch(r'\s*(?:,\s*(?:(?:y|e|and|o|or|ou)\s*)?|(?:y|e|and|o|or|ou)\s+)', text[previous_end:match.start()]))
                if definition['clave'] == 'idioma':
                    labelled = re.search(r'\b(?:idiomas?|languages?)\s*:?\s*$', prefix)
                    introduced = re.search(r'\b(?:en|in|em|sin|excepto|except|without|no|not)\s*$', prefix)
                    named = normalize_text(match.group()) != normalize_text(value)
                    if not (labelled or named and introduced or coordinated and (named or codes_allowed)):
                        continue
                    codes_allowed = bool(labelled or coordinated and codes_allowed)
                # La negación debe gobernar la restricción, no un tema anterior.
                negated = re.search(r'\b(?:no\s+(?:(?:esten|sean|estén|este|esté|publicados?|publicadas?)\s+)*|sin\s+|excepto\s+|except\s+|not\s+|without\s+)(?:(?:articulos?|articles?|publicaciones?|papers?|idioma|language)\s+)?(?:(?:en|in|em)\s+)?$', prefix)
                operator = 'excluir' if negated else previous_operator if coordinated else 'incluir'
                start = negated.start() if negated else match.start()
                evidence = folded_text(prompt)[start:match.end()]
                claims.append(FilterClaim(id=definition['id'], valor=[value], evidencia=evidence, operador=operator))
                previous_end, previous_operator = match.end(), operator
        elif definition['tipo'] == 'rango_anios':
            match = re.search(r'\b(\d{4})\s*(?:[-–—]|a|al|y|hasta|to|and|ate)\s*(\d{4})\b', text)
            if match:
                claims.append(FilterClaim(id=definition['id'], valor=f'{match[1]}-{match[2]}', evidencia=match.group()))
            else:
                match = re.search(r'\b(desde|since|a partir de|hasta|until|antes de|before|despues de|after|en|in)\s+(\d{4})\b', text)
                if match:
                    relation, year = match.groups()
                    operator = {'desde': '>=', 'since': '>=', 'a partir de': '>=', 'hasta': '<=', 'until': '<=', 'antes de': '<', 'before': '<', 'despues de': '>', 'after': '>'}.get(relation, '=')
                    claims.append(FilterClaim(id=definition['id'], valor=operator + year, evidencia=match.group()))
    return claims


def exclusion_labels(claims, definitions):
    names = {d['id']: d['nombre'] for d in definitions}
    return list(dict.fromkeys(names[c.id] + ' (excluir: ' + ', '.join(c.valor) + ')'
                             for c in claims if c.operador == 'excluir'))


def explicit_publication_languages(prompt, claims, definitions):
    """Identifica evidencia literal de idioma de publicación, separada del tema."""
    text = normalize_text(prompt)
    language_ids = {item['id'] for item in definitions if item['clave'] == 'idioma'}
    tail = re.search(r'[,;]\s*(?:en|in|em)\s+([^,;.!?]+)[.!?]?\s*$', prompt, re.I)
    trailing = f' {normalize_text(tail[1])} ' if tail else ''
    protected = set()
    for claim in claims:
        if claim.id not in language_ids:
            continue
        evidence = normalize_text(claim.evidencia)
        prefix = r'\b(?:idiomas?|languages?|publicad[oa]s?|published)\s+(?:(?:en|in|em)\s+)?'
        if f' {evidence} ' in trailing or re.search(prefix + re.escape(evidence) + r'\b', text):
            protected.add((claim.id, evidence))
    return protected

