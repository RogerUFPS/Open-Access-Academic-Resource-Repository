"""Convierte una lectura estructurada en grupos de búsqueda anclados al usuario."""
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
from itertools import product
import json
import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .boolean_query import BOOLEAN_OPERATORS, explicit_boolean, format_boolean, parse_boolean
from .config import RESOURCES_DIR
from .query_planning import DISJUNCTION, EXCLUSION, GENERAL_SYNTAX, NEGATION, matches, plan_topic
from .text import query_text
from .thesaurus import concept_identifier, labels_and_relations


Language = Literal["es", "en", "pt"]
TermKind = Literal["canonico", "sinonimo", "sigla", "traduccion", "truncamiento"]
Variant = Literal["precisa", "amplia", "bilingue", "ingles", "portugues", "interpretacion", "original"]
SemanticKind = Literal["equivalente", "traduccion", "sigla", "hiperonimo", "hiponimo", "relacionado", "otro_sentido"]
MAX_TERMS = 25
MAX_PHRASE_WORDS = 4
EDGE_WORDS = frozenset(
    "a al among and as between com como con da das de del do dos e el em en entre for in la las los "
    "mediante o of on or ou para per por que se sobre su sus the to un una using via with within y".split()
)
FRAMING = re.compile(
    r"\b(?:y sus|y su|and its)\s+(?=efectos?\b|consecuencias?\b|concecuencias?\b|impactos?\b)"
    r"|\b(?:el |la |los |las )?(?:uso|influencia|aplicaci[oó]n|impactos?|efectos?|avances|"
    r"consecuencias|concecuencias) (?:del?|en)\b|\bcomo afecta(?:n)?\b", re.I
)
AGE = re.compile(r"\b(?:de |entre |aged? )?(\d{1,3})\s*(?:a|y|to|and|[-–])\s*(\d{1,3})\s*(?:años|anos|years(?: old)?)\b", re.I)
PERSPECTIVE_EXCLUSION = re.compile(r"\s+(?:y|and|e)\s+no\s+(.+)$", re.I)
SCAFFOLD = re.compile(
    r"\b(?:aplicad[oa]s?\s+(?:a|al)|applied\s+to|especialmente\s+(?:en|a|em)|"
    r"particularly\s+in|principalmente\s+(?:en|em)|mediante|desde(?:\s+(?:el|la))?|"
    r"con\s+enfoque\s+en|con\s+respecto\s+a|por\s+meio\s+de)\b", re.I
)
CONTEXTUAL_CANONICAL = (
    (re.compile(r"\bconsejos\b", re.I),
     re.compile(r"\ben (?:los )?consejos\b.*\b(?:rendimiento financiero|gobierno corporativo|empresas)\b", re.I),
     "consejos de administración", "LOCAL:corporate-boards"),
)
SAFE_REPAIRS = {"concecuencias": "consecuencias", "celu": "teléfono móvil",
                "educatinal": "educational", "acessiblidade": "acessibilidade"}
TERM_SPELLINGS = {"perdida de bosques": "pérdida de bosques", "gentrificacion": "gentrificación",
                  "america latina": "América Latina", "latin america": "Latin America",
                  "brasil": "Brasil", "brazil": "Brazil"}
INVALID_LABEL = re.compile(r"\b(?:conflitos sociales|desbosque|culture of work)\b", re.I)
POPULATION = r"(?:adolescentes|estudiantes|niños|niñas|adultos mayores|pacientes|mujeres|jóvenes|personas|cuidadores)"
REGIONS = {
    "latinoamerican": "América Latina", "colombian": "Colombia", "europe": "Europa",
    "brasileñ": "Brasil", "brasileir": "Brasil", "mexican": "México", "argentin": "Argentina",
}
REGIONAL_POPULATION = re.compile(
    rf"\b({POPULATION})\s+({'|'.join(REGIONS)})[oa]s?\b", re.I
)
FACET_ADJECTIVE = r"(?:negativos|positivos|psicológicos|sociales|económicos|ambientales|físicos)"
RELATION_LIST = re.compile(
    rf"^(?:los )?(efectos|impactos) ({FACET_ADJECTIVE}(?:(?:, ?| y ){FACET_ADJECTIVE})+) (?:del|de) (.+)$", re.I
)
RELATION = re.compile(r"\b(?:causas?|efectos?|impactos?|consecuencias?|influencia|relaci[oó]n|beneficios?|"
                      r"riesgos?|effects?|causes?|impact|efeitos?|riscos?)\b", re.I)
RELATION_PREFIX = re.compile(r"^(?:(?:los?|las?) )?" + RELATION.pattern + r"\s+(?:de|del|en|of|da|do)\s+", re.I)
GENERIC_WORDS = {"personas", "people", "pessoas"}
BROAD_TOPICS = {"educacion", "enfermedades", "tecnologia", "estres", "conflictos sociales",
                "tecnologia y sociedad", "education", "diseases", "technology", "stress",
                "educacao", "doencas", "tecnologia e sociedade", "estresse"}
QUALIFIERS = tuple(re.compile(pattern) for pattern in (
    r"\b(?:latinoamerican\w*|latin[ -]american\w*|america latina|latin america|latam)\b",
    r"\b(?:adolescent\w*|teens?|teenagers?)\b",
    r"\b(?:hospitalari\w*|hospital[ -]acquired|nosocomial\w*|hospital)\b",
    r"\b(?:industriales?|industrial(?:s|is)?)\b",
    r"\b(?:rurales?|rural)\b",
    r"\b(?:urban[oa]s?|urban)\b",
    r"\b(?:renov[aá]ve(?:l|is)|renovabl\w*|renewable\w*)\b",
    r"\b(?:adultos mayores|mayores de edad avanzada|edad avanzada|older adults?|elderly|idos[oa]s?)\b",
))
AMBIGUOUS = {
    "agua": ("contaminación del agua", "escasez de agua", "tratamiento del agua"),
    "bancos": ("bancos financieros", "bancos de sangre", "bancos de datos"),
    "jaguares": ("jaguares animales", "vehículos Jaguar", "equipos deportivos Jaguares"),
}


class CandidateTerm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    texto: str = Field(min_length=1, max_length=160)
    idioma: Language
    tipo: TermKind
    relacion: SemanticKind | None = None


class DraftConcept(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rol: Literal["objeto", "poblacion", "contexto", "metodo", "resultado", "relacion"]
    texto_usuario: str = Field(min_length=1, max_length=300)
    terminos: list[CandidateTerm] = Field(min_length=1, max_length=8)
    mas_estrechos: list[str] = Field(default_factory=list, max_length=3)
    sentido_en_contexto: str = Field(default="", max_length=160)
    tecnico: bool = True
    sentidos_posibles: list[str] = Field(default_factory=list, max_length=3)


class Correction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    original: str = Field(min_length=1, max_length=80)
    corregido: str = Field(min_length=1, max_length=80)


class ConceptDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conceptos: list[DraftConcept] = Field(max_length=8)
    correcciones: list[Correction] = Field(default_factory=list, max_length=8)
    ambiguedad: list[str] = Field(default_factory=list, max_length=3)
    descartado_del_prompt: list[str] = Field(default_factory=list, max_length=12)
    grupos_sin_traduccion: list[str] = Field(default_factory=list, max_length=8)
    frases_largas: list[str] = Field(default_factory=list, max_length=8)
    terminos_dudosos: list[str] = Field(default_factory=list, max_length=12)


class ReviewedTerm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: int = Field(ge=0, lt=64)
    relacion: SemanticKind
    conserva_sentido: bool


class ConceptReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    terminos: list[ReviewedTerm] = Field(max_length=64)
    correcciones: list[int] = Field(default_factory=list, max_length=8)


class IndexedTerms(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: int = Field(ge=0, lt=8)
    terminos: list[CandidateTerm] = Field(min_length=1, max_length=8)


class AnchoredTerms(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conceptos: list[IndexedTerms] = Field(max_length=8)


@dataclass(frozen=True)
class Term:
    text: str
    language: Language
    kind: TermKind
    source: Literal["usuario", "vocabulario", "modelo"]
    reference: str | None = None


@dataclass(frozen=True)
class Concept:
    anchor: str
    role: str
    terms: tuple[Term, ...]
    originals: tuple[str, ...] = ()
    sense: str = ""
    technical: bool = True


@dataclass(frozen=True)
class SearchMap:
    language: Language
    concepts: tuple[Concept, ...] = ()
    exclusions: tuple[str, ...] = ()
    expression: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    suggestions: tuple[str, ...] = ()


def display_text(text):
    """Normaliza espacios y Unicode, conservando acentos, grafía técnica y ñ."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def reaccent(topic, source):
    words = {query_text(word): word for word in re.findall(r"\w+(?:(?:[./-]\w+)|[+#]+)*", source)}
    return re.sub(r"\w+(?:(?:[./-]\w+)|[+#]+)*",
                  lambda match: match[0] if match[0] in BOOLEAN_OPERATORS else words.get(
                      query_text(match[0]), match[0]), topic)


def term_ok(text):
    words = query_text(text).split()
    return (bool(words) and words[0] not in EDGE_WORDS and words[-1] not in EDGE_WORDS
            and len(text) <= 300 and not any(char in text for char in '":()*?\\[]{}<>')
            and not any(word in BOOLEAN_OPERATORS for word in text.split())
            and any(char.isalnum() for char in text))


def compact_term(text):
    return (term_ok(text) and len(text.split()) <= MAX_PHRASE_WORDS and not SCAFFOLD.search(text)
            and not REGIONAL_POPULATION.search(text)
            and not re.search(r"\s(?:para|for|y|and|ou|or)\s", text, re.I))


def normalize_term(text):
    text = display_text(text)
    if _key(text) in TERM_SPELLINGS:
        return TERM_SPELLINGS[_key(text)]
    if _key(text) == "amazonia":
        return "Amazonía" if "í" in text.lower() else "Amazonia"
    words = text.split()
    if not words or len(words) > 1 and all(word.istitle() for word in words):
        return text
    if words[0].isalpha() and words[0].istitle():
        return text[0].lower() + text[1:]
    return text


def _key(text):
    return query_text(text).replace("–", "-")


def _contains(source, span):
    return bool(span) and f" {span} " in f" {source} "


def _in_source(source, span):
    return _contains(_key(source), _key(span))


def _tokens(text):
    return {word for word in _key(text).split() if word not in EDGE_WORDS | GENERIC_WORDS
            and not RELATION.fullmatch(word) and word not in {"afecta", "concecuencias", "uso"}}


def broad_topic(topic):
    return _key(topic) in BROAD_TOPICS | {"estres en personas", "estres de personas"}


def _clean_fragment(text):
    text = RELATION_PREFIX.sub("", FRAMING.sub(" ", text)).strip(" ,;.")
    words = text.split()
    while words and _key(words[0]) in EDGE_WORDS:
        words.pop(0)
    while words and _key(words[-1]) in EDGE_WORDS:
        words.pop()
    return " ".join(words)


def split_scope(topic):
    age_notes = tuple(f"Conserva la edad de {m[1]} a {m[2]} años al seleccionar estudios."
                      for m in AGE.finditer(topic))
    topic = display_text(AGE.sub(" ", topic))
    topic = re.sub(r"\btratar (?=aguas? residuales?\b)", "tratamiento de ", topic, flags=re.I)
    parts = re.split(EXCLUSION.pattern, topic, maxsplit=1, flags=re.I)
    if len(parts) == 2:
        target = display_text(parts[1]).strip(" .;,:")
        if term_ok(target) and re.fullmatch(r"[\w-]{3,}", target) and not NEGATION.search(_key(target)):
            return parts[0], (target,), age_notes
        return parts[0], (), (*age_notes, f"Revisa manualmente la exclusión al seleccionar estudios: {target}.")
    if re.search(r"\b(?:perspectiva|enfoque|perspective)\b", topic, re.I):
        match = PERSPECTIVE_EXCLUSION.search(topic)
        if match:
            positive = re.sub(r"\s+desde un[ao]? (?:perspectiva|enfoque) econ[oó]mic[oa]\b", " en economía",
                              topic[:match.start()], flags=re.I)
            return positive, (), (*age_notes, "Selecciona estudios por el enfoque solicitado al revisar títulos y resúmenes.")
    match = re.search(r"\s+(?:pero no|but not|mas não)\s+([\w-]{3,})$", topic, re.I)
    if match:
        return topic[:match.start()], (match[1],), age_notes
    return topic, (), age_notes


def candidate_records(topic, draft, language=None, allowed=None):
    """Conserva el motivo de descarte incluso antes de consultar E5."""
    seen = set()
    for concept in draft.conceptos:
        for term in concept.terminos:
            reason = None
            key = (_key(concept.texto_usuario), _key(term.texto), term.idioma)
            if key in seen:
                reason = "duplicado_propuesto"
            elif not _in_source(topic, concept.texto_usuario):
                reason = "sin_ancla_literal"
            elif not compact_term(term.texto) or INVALID_LABEL.search(term.texto):
                reason = "forma"
            elif _in_source(concept.texto_usuario, term.texto):
                reason = "duplicado_literal"
            elif term.idioma != language and allowed is not None and term.idioma not in allowed:
                reason = "idioma"
            elif language and term.idioma != language and term.tipo not in {"traduccion", "sigla"}:
                reason = "tipo_inconsistente"
            elif language and term.idioma == language and term.tipo == "traduccion":
                reason = "tipo_inconsistente"
            elif term.relacion in {"hiperonimo", "hiponimo", "relacionado", "otro_sentido"}:
                reason = term.relacion
            elif (term.tipo == "sigla" or re.fullmatch(r"[A-Z]{1,2}", term.texto)) and not re.fullmatch(
                    r"[A-Z][A-Z0-9-]{2,}", term.texto):
                reason = "sigla_ambigua"
            elif not _keeps_scope(concept.texto_usuario, term.texto):
                reason = "cambio_de_alcance"
            elif language and _vocabulary_conflict(concept.texto_usuario, language, term):
                reason = "conflicto_vocabulario"
            if reason is None:
                seen.add(key)
            yield concept, term, reason


def review_candidates(topic, draft, language=None, allowed=None):
    return [(concept.texto_usuario, term) for concept, term, reason in
            candidate_records(topic, draft, language, allowed) if reason is None]


def _keeps_scope(anchor, term):
    source, target = _key(anchor), _key(term)
    if source in {"covid-19", "covid19", "covid"}:
        return target in {"covid-19", "covid19", "covid", "coronavirus disease 2019",
                          "enfermedad por coronavirus 2019", "doenca por coronavirus 2019"}
    if source == "calentamiento global" and target in {"cambio climatico", "climate change", "mudanca climatica"}:
        return False
    if re.search(rf"\b{POPULATION}\b", source) and len(_tokens(source)) >= 4:
        if re.search(r"\b(?:en|entre|among|for|para)\b", source):
            return False  # La población debe ser un bloque propio antes de ampliar.
    if set(re.findall(r"\d+", source)) != set(re.findall(r"\d+", target)):
        return False
    return all(not marker.search(source) or marker.search(target) for marker in QUALIFIERS)


def _dedupe(terms, limit=8):
    result = []
    for term in terms:
        key = _key(term.text)
        if any(_key(old.text) == key and old.language == term.language for old in result):
            continue
        result.append(term)
        if len(result) == limit:
            break
    return tuple(result)


@lru_cache(maxsize=1)
def specialized_vocabulary():
    return json.loads((RESOURCES_DIR / "search/specialized-vocabulary.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=4096)
def _vocabulary_ids(text, language):
    local = [f'{row["source"]}:{row["id"]}' for row in specialized_vocabulary()["labels"]
             if text in {_key(value) for value in row["labels"].get(language, [])}]
    unesco = concept_identifier(text, language)
    return {*local, *([f"UNESCO:{unesco}"] if unesco else [])}


def _vocabulary_conflict(anchor, language, term):
    source = _vocabulary_ids(_key(anchor), language)
    target = _vocabulary_ids(_key(term.texto), term.idioma)
    curated_source = {value for value in source if value.startswith("LOCAL:")}
    curated_target = {value for value in target if value.startswith("LOCAL:")}
    if curated_source and curated_target:
        return curated_source.isdisjoint(curated_target)
    return any(left.partition(":")[0] == right.partition(":")[0] and left != right
               for left in source for right in target) and not source.intersection(target)


def known_concept(text, language):
    return bool(_vocabulary_ids(_key(text), language))


def _known_terms(text, language, allowed):
    equivalents = []
    for _, _, family, anchor in matches(_key(text), language):
        if anchor in family["expand_from"] and _key(text).endswith(anchor):
            equivalents.extend(Term(_replace_term(text, anchor, value), language, "sinonimo", "vocabulario",
                                    family["id"]) for value in family["surface_terms"])
    local, related = labels_and_relations(_key(text), language, preserve_labels=True)
    vocabulary = specialized_vocabulary()
    controlled = [row for row in vocabulary["labels"]
                  if _key(text) in {_key(value) for value in row["labels"].get(language, [])}]
    if not controlled:
        equivalents.extend(Term(value, language, "sinonimo", "vocabulario", source) for value, source in local)
        if "en" in allowed and language == "es":
            terms, _ = labels_and_relations(_key(text), language, allow_english=True, preserve_labels=True)
            equivalents.extend(Term(value, "en", "traduccion", "vocabulario", source) for value, source in terms
                               if (value, source) not in local)
    for row in controlled:
        equivalents.extend(Term(value, lang, "sinonimo" if lang == language else "traduccion",
                                "vocabulario", f'{row["source"]}:{row["id"]}')
                           for lang, values in row["labels"].items() if lang in allowed or lang == language
                           for value in values)
    suggestions = [value for value, _ in related]
    suggestions.extend(row["label"] for row in vocabulary["related"]
                       if _key(text) in {_key(value) for value in row["anchors"].get(language, [])})
    return [Term(term.text if term.reference and term.reference.startswith("LOCAL:") else normalize_term(term.text),
                 term.language, term.kind, term.source, term.reference)
            for term in equivalents if compact_term(term.text)
            and not INVALID_LABEL.search(term.text) and not re.fullmatch(r"[A-Z]{1,2}", term.text)], suggestions


def _concept(anchor, role, canon, terms, language, allowed, *, corrected=False, sense="", technical=True):
    reviewed, suggestions = _known_terms(anchor, language, allowed)
    if canon.text != anchor:
        more, neighboring = _known_terms(canon.text, language, allowed)
        reviewed.extend(more)
        suggestions.extend(neighboring)
    source = Term(anchor, language, "canonico", "usuario")
    options = _dedupe([canon, *([] if corrected else [source]), *reviewed, *terms], limit=24)
    # Una traducción de cada idioma disponible sobrevive al límite por grupo.
    representatives = [next((term for term in options if term.language == lang), None)
                       for lang in sorted(allowed - {language})]
    reserved = [term for term in representatives if term is not None]
    options = [term for term in options if term not in reserved][:8 - len(reserved)]
    return Concept(anchor, role, tuple([*options, *reserved]), sense=sense, technical=technical), suggestions


def _literal_anchors(scope, language, keywords=()):
    """Divide conectores fuertes primero; conserva términos cortos y unidades revisadas."""
    pieces = re.split(
        r"\s+(?:en|entre|para|y|como|in|among|between|within|for|and|em|e)\s+|[,;]"
        r"|\s+(?:de|a|of|da|do)\s+(?:la|las|los|the)\s+"
        r"|(?<=detección)\s+de\s+|(?<=detection)\s+of\s+", scope,
        flags=re.I,
    )
    for piece in pieces:
        piece = _clean_fragment(piece)
        if not piece:
            continue
        words = piece.split()
        if compact_term(piece) and _tokens(piece) and not any(RELATION.fullmatch(word) for word in words):
            yield piece
            continue
        # Un segmento largo desconocido se recupera como términos, sin imponer adyacencia.
        position = 0
        while position < len(words):
            for size in range(min(MAX_PHRASE_WORDS, len(words) - position), 0, -1):
                anchor = " ".join(words[position:position + size])
                if compact_term(anchor) and _tokens(anchor) and not RELATION.match(anchor) and (
                        size == 1 or _vocabulary_ids(_key(anchor), language) or _key(anchor) in keywords):
                    yield anchor
                    position += size
                    break
            else:
                position += 1


def _local_canonical(anchor, scope, language):
    if language != "es":
        return None
    if _key(anchor) == "ia":
        return Term("inteligencia artificial", "es", "canonico", "vocabulario", "MESH:D001185")
    return next((Term(text, language, "canonico", "vocabulario", reference)
                 for literal, context, text, reference in CONTEXTUAL_CANONICAL
                 if literal.fullmatch(anchor) and context.search(scope)), None)


def build_map(topic, language, *, draft=None, accepted=(), corrections=(), english=True,
              allowed_languages=("es", "en"), keywords=()):
    explicit = explicit_boolean(topic)
    if explicit:
        return SearchMap(language, expression=explicit), {}
    topic, exclusions, notes = split_scope(topic)
    allowed = set(allowed_languages)
    if not english and language != "en":
        allowed.discard("en")
    if broad_topic(topic):
        notes += ("Para acotar: indica una población o nivel, el contexto, el método o una región.",)
        if _key(topic) in {"tecnologia y sociedad", "tecnologia e sociedade"}:
            notes += ("Por ejemplo, elige una tecnología y un efecto social concreto.",)
    draft = draft or ConceptDraft(conceptos=[])
    reviewed = {(anchor, term.texto, term.idioma) for index, (anchor, term) in enumerate(
        review_candidates(topic, draft, language, allowed)) if index in accepted}
    scope = _clean_fragment(topic)
    relation = RELATION_LIST.fullmatch(scope)
    if relation:
        scope = relation[3]
    scope = re.sub(rf"\s+de (?={POPULATION}\b)", " en ", scope, flags=re.I)
    regions = list(REGIONAL_POPULATION.finditer(scope))
    scope = REGIONAL_POPULATION.sub(lambda row: f"{row[1]} en {REGIONS[row[2].lower()]}", scope)
    scope = SCAFFOLD.sub(" en ", scope)
    repaired = []
    for index, item in enumerate(draft.correcciones):
        original, fixed = _key(item.original), display_text(item.corregido)
        if (index in corrections and _in_source(scope, original) and (term_ok(fixed) or fixed == "consecuencias")
                and SequenceMatcher(None, original, _key(fixed)).ratio() >= .76):
            repaired.append((item.original, fixed))
    for original, fixed in SAFE_REPAIRS.items():
        if _in_source(topic, original) and not any(_key(old) == original for old, _ in repaired):
            repaired.append((original, fixed))
    for original, fixed in repaired:
        scope = _replace_term(scope, original, fixed)
    scope = re.sub(r"\s+(?:(?:y )?sus )?(?:" + RELATION.pattern + r")$", "", scope, flags=re.I)

    # Es preferible conservar la lógica literal a pedir al modelo que la reinterprete.
    if re.compile(DISJUNCTION.pattern, re.I).search(topic) or NEGATION.search(_key(topic)):
        literal = plan_topic(topic, language=language)
        if literal.reason == "alcance_disyuntivo_no_verificable":
            return SearchMap(language, notes=notes), {"requiere_agrupar_alternativas": True}
        if literal.opaque:
            notes += ("La negación describe el tema; verifica su alcance en el buscador.",)
            if not compact_term(topic):
                chunks = tuple(_literal_anchors(scope, language, keywords))
                if not any(NEGATION.search(_key(chunk)) and len(chunk.split()) > 1 for chunk in chunks):
                    return SearchMap(language, notes=notes), {"requiere_acotar_negacion": True}
                groups = tuple(Concept(chunk, "objeto", (Term(chunk, language, "canonico", "usuario"),), (chunk,))
                               for chunk in chunks)
                return SearchMap(language, groups, exclusions, notes=notes), {"fallback": True, "negacion_literal": True}
        groups = []
        for group in literal.groups:
            originals = tuple(reaccent(value, topic) for value in group.originals)
            if not all(compact_term(value) for value in originals):
                if literal.opaque:
                    return SearchMap(language, notes=notes), {"requiere_acotar_negacion": True}
                return SearchMap(language, notes=notes), {"requiere_agrupar_alternativas": True}
            terms = tuple(Term(value, language, "canonico", "usuario") for value in originals)
            groups.append(Concept(originals[0], "objeto", terms, originals))
        return SearchMap(language, tuple(groups), exclusions, notes=notes), {}

    groups, suggestions, rejected_groups = [], [], []
    for item in draft.conceptos:
        if not _in_source(topic, item.texto_usuario):
            rejected_groups.append((item.texto_usuario, "sin_ancla_literal"))
            continue
        anchor = _clean_fragment(reaccent(item.texto_usuario, topic))
        region = next((REGIONS[row[2].lower()] for row in regions
                       if _key(anchor) == _key(row[0].split()[-1])), None)
        anchor = region or anchor
        anchored = anchor
        for original, fixed in repaired:
            anchored = _replace_term(anchored, original, fixed)
        if item.rol == "relacion" or RELATION.fullmatch(anchor) or not _tokens(anchor):
            rejected_groups.append((item.texto_usuario, "relacion_o_ruido"))
            continue
        compound = re.search(r"\s(?:en|em|entre|among|within|between)\s", anchor, re.I)
        if (not compact_term(anchor) or compound and not known_concept(anchor, language)
                or not _tokens(anchored) <= _tokens(scope)
                or any(_key(group.anchor) == _key(anchor) for group in groups)):
            rejected_groups.append((item.texto_usuario, "forma_cobertura_o_duplicado"))
            continue
        accepted_terms = [Term(normalize_term(term.texto) if item.tecnico else display_text(term.texto),
                               term.idioma, term.tipo, "modelo")
                          for term in item.terminos
                          if (item.texto_usuario, term.texto, term.idioma) in reviewed
                          and (term.idioma == language or term.idioma in allowed_languages)
                          and (english or term.idioma != "en" or language == "en")]
        canon = next((term for term in accepted_terms if term.kind == "canonico"
                      and term.language == language), Term(anchor, language, "canonico", "usuario"))
        corrected = False
        for original, fixed in repaired:
            if _key(anchor) == _key(original):
                canon = Term(fixed, language, "canonico", "vocabulario" if _key(original) in SAFE_REPAIRS else "modelo")
                corrected = True
        local = _local_canonical(anchor, scope, language)
        if local:
            canon = local
            accepted_terms = [term for term in accepted_terms
                              if local.reference in _vocabulary_ids(_key(term.text), term.language)]
        if len(_tokens(canon.text) & _tokens(anchor)) and _tokens(canon.text) < _tokens(anchor):
            canon = Term(anchor, language, "canonico", "usuario")
        group, related = _concept(anchor, item.rol, canon, accepted_terms, language, allowed,
                                  corrected=corrected or bool(local or region), sense=item.sentido_en_contexto,
                                  technical=item.tecnico)
        groups.append(group)
        suggestions.extend(related)
        suggestions.extend(value for value in item.mas_estrechos if compact_term(value))

    def evidence(group):
        words = _tokens(group.anchor)
        for original, fixed in repaired:
            if _tokens(original) and _tokens(original) <= words:
                words |= _tokens(fixed)
        return words

    missing_in_draft = _tokens(scope) - {word for group in groups for word in evidence(group)}
    required = _tokens(scope)
    seen = required - missing_in_draft
    for anchor in _literal_anchors(scope, language, keywords):
        words = _tokens(anchor)
        uncovered = words - seen
        fragments = [group for group in groups if _tokens(group.anchor) < words]
        fixed = (len(words) > 1 and bool(_vocabulary_ids(_key(anchor), language))
                 and not any(_in_source(group.anchor, anchor) for group in groups))
        if not uncovered and not (fixed and fragments):
            continue
        if fixed:
            for group in fragments:
                groups.remove(group)
                rejected_groups.append((group.anchor, "fragmento_de_un_termino_establecido"))
        elif words & seen:
            anchor = " ".join(word for word in anchor.split() if _key(word) in uncovered)
        if not compact_term(anchor):
            continue
        local = _local_canonical(anchor, scope, language)
        canon = local or Term(normalize_term(anchor), language, "canonico", "usuario")
        group, related = _concept(anchor, "objeto", canon, [], language, allowed, corrected=bool(local))
        groups.append(group)
        seen.update(words)
        suggestions.extend(related)
    groups = _without_redundant_groups(groups)
    covered = {word for group in groups if group.role != "relacion" for word in evidence(group)}
    missing = required - covered
    if missing:
        groups = []
    if relation and groups:
        facets = tuple(f"{relation[1]} {word}" for word in re.split(r", ?| y ", relation[2], flags=re.I))
        notes += ("Para acotar, revisa por separado: " + "; ".join(facets) + ".",)
    return SearchMap(language, tuple(groups), exclusions, notes=notes,
                     suggestions=tuple(dict.fromkeys(suggestions))[:3]), {
        "correcciones": repaired, "cobertura_faltante_en_mapa": sorted(missing_in_draft),
        "grupos_descartados": rejected_groups, "cobertura_sin_resolver": sorted(missing),
        "fallback": not draft.conceptos or bool(missing_in_draft),
        "motivo_fallback": ("sin_mapa_utilizable" if not draft.conceptos else
                            "cobertura_insuficiente" if missing_in_draft else None),
        "poblaciones_separadas": [row[0] for row in regions],
    }


def _replace_term(text, before, after):
    return re.sub(rf"(?<!\w){re.escape(reaccent(before, text))}(?!\w)", lambda _: after, text, flags=re.I)


def _without_redundant_groups(groups):
    ordered = sorted(groups, key=lambda group: -len(_tokens(group.anchor)))
    kept = list(groups)
    for group in ordered:
        earlier = [other for other in kept if other != group]
        included = [other for other in earlier if _in_source(group.anchor, other.anchor)]
        if len(included) > 1 and _tokens(group.anchor) <= set().union(*(_tokens(other.anchor) for other in included)):
            kept.remove(group)
        elif any(_in_source(other.anchor, group.anchor) for other in earlier):
            kept.remove(group)
    return kept


def valid_chain(chain, *, max_length=8000):
    return bool(chain and len(chain) <= max_length and parse_boolean(chain))


def render_variants(plan, syntax, *, platform=False):
    operators = syntax["operadores"]
    parentheses = syntax["parentesis"]
    phrase = syntax.get("frase_exacta")
    truncation = syntax.get("truncamiento")
    limit = syntax.get("max_longitud") or 8000
    grouped = operators["OR"] and parentheses

    def operand(text):
        if " " not in text:
            return text
        if phrase and compact_term(text):
            return phrase.replace("{}", text)
        return text if not phrase and compact_term(text) else ""

    def render(kind):
        target = {"ingles": "en", "portugues": "pt"}.get(kind, plan.language)
        options = []
        required = []
        if plan.exclusions and target != plan.language:
            return [], False
        for concept in (group for group in plan.concepts if group.role != "relacion"):
            if concept.originals:
                if kind in {"ingles", "portugues", "bilingue"}:
                    return [], False
                terms = concept.originals
                minimum = len(terms)
            elif kind == "precisa":
                terms = (concept.terms[0].text,)
                minimum = 1
            else:
                alternates = [term for term in concept.terms if term.language == target
                              and term.kind != "truncamiento" and (kind == "amplia" or term.kind != "sigla")]
                minimum = 1
                if kind == "bilingue":
                    other = bilingual_language
                    translated = [term for term in concept.terms if term.language == other
                                  and term.kind not in {"sigla", "truncamiento"}]
                    if concept.technical and not translated:
                        return [], False
                    # Las formas compartidas cuentan como traducción, sin repetir el operando.
                    if alternates and translated and _key(alternates[0].text) != _key(translated[0].text):
                        alternates = [alternates[0], translated[0], *alternates[1:], *translated[1:]]
                        minimum = 2
                    elif translated:
                        alternates.extend(translated)
                terms = tuple(term.text for term in alternates)
                if kind == "amplia" and truncation:
                    terms += tuple(truncation.replace("{}", term.text) for term in concept.terms
                                   if term.language == target and term.kind == "truncamiento"
                                   and re.fullmatch(r"[^\W\d_]{5,}", term.text))
            options.append(tuple(dict.fromkeys(terms)))
            required.append(minimum)
        if not options or len(options) > 1 and not operators["AND"]:
            return [], False
        # Presupuestar primero un representante de cada grupo y las exclusiones.
        budget = MAX_TERMS - sum(required) - len(plan.exclusions)
        if budget < 0 or any(len(group) < minimum for group, minimum in zip(options, required)):
            return [], False
        counts = required[:]
        for offset in range(1, 8):
            for index, group in enumerate(options):
                if budget and counts[index] < len(group) and counts[index] <= offset:
                    counts[index] += 1
                    budget -= 1
        groups = [tuple(operand(term) for term in group[:count]) for group, count in zip(options, counts)]
        if any(not term for group, minimum in zip(groups, required) for term in group[:minimum]):
            return [], False
        groups = [tuple(term for term in group if term) for group in groups]
        if not grouped:
            originals = [group[:minimum] for group, minimum in zip(groups, required)]
            count = 1
            for group in originals:
                count *= len(group)
            if count > 3 or count > 1 and not operators["OR"]:
                return [], False
            combinations = list(product(*originals))
            base = combinations[0]
            if kind != "precisa" and count == 1:
                for index, group in enumerate(groups):
                    if len(group) > 1:
                        combinations.append(base[:index] + (group[1],) + base[index+1:])
            chains = [" AND ".join(parts) for parts in combinations[:3]]
        else:
            chains = [" AND ".join("(" + " OR ".join(group) + ")" if len(group) > 1 else group[0]
                                   for group in groups)]
        excluded = [operand(term) for term in plan.exclusions]
        omitted = bool(excluded) and not (operators["AND"] and operators["NOT"] and all(excluded))
        if excluded and not omitted:
            exclusion_template = syntax.get("exclusion_tematica")
            excluded = [exclusion_template.replace("{}", term) if exclusion_template else term for term in excluded]
            joiner = syntax.get("operador_exclusion", " AND NOT ")
            chains = [chain + "".join(joiner + term for term in excluded) for chain in chains]
        return [chain for chain in chains if valid_chain(chain, max_length=limit)], omitted

    if plan.expression:
        if (any(part in BOOLEAN_OPERATORS and not operators[part] for part in plan.expression)
                or not parentheses and "(" in plan.expression
                or not phrase and any('"' in part for part in plan.expression)):
            return [], False
        chain = format_boolean(plan.expression)
        return ([("original", chain)] if valid_chain(chain, max_length=limit) else []), False

    variants, omitted_exclusion = {}, False
    order = ["precisa", "amplia", *(["ingles"] if plan.language != "en" else []),
             *(["portugues"] if plan.language != "pt" else [])]
    translated_languages = {term.language for concept in plan.concepts for term in concept.terms
                            if term.language != plan.language and term.kind == "traduccion"}
    bilingual_language = next((language for language in ("en", "es", "pt") if language in translated_languages), None)
    if grouped and not platform and not plan.exclusions and bilingual_language:
        order.append("bilingue")
    for kind in order:
        chains, omitted = render(kind)
        omitted_exclusion |= omitted and bool(chains)
        for chain in chains:
            variants.setdefault(chain, kind)
    return [(kind, chain) for chain, kind in list(variants.items())[:3 if platform else 5]], omitted_exclusion


GENERAL_CAPABILITIES = {**GENERAL_SYNTAX, "frase_exacta": '"{}"'}
