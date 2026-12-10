"""Planes extractivos y equivalentes revisados; sin autoridad sobre el catálogo.

Una propuesta del LLM no es evidencia de equivalencia. Solo se admite dentro
de una familia explícita en el idioma del usuario. Similitud E5, títulos y
ejemplos RAG nunca habilitan términos nuevos en este módulo.
"""
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import json
import re
import unicodedata

from .config import RESOURCES_DIR
from .search import build_topic_query
from .text import query_text

GENERAL_SYNTAX = {'operadores': {'AND': True, 'OR': True, 'NOT': False}, 'parentesis': True}
NEGATION = re.compile(r'\b(?:sin|no|not|without|excepto|except|excluding|excluyendo|sem|nao)\b')
DISJUNCTION = re.compile(r'\s+(?:o|or|ou)\s+')
CONNECTOR = re.compile(r'\s+(?:mediante|a traves de|por meio de|using|through|via|con|with|com|en|in|em|para|for|y|and|e)\s+')


def safe_proposals(value):
    """Una sugerencia auxiliar mal formada no invalida una intención válida."""
    if not isinstance(value, list):
        return []
    return [row for row in value[:8] if isinstance(row, dict) and set(row) == {'original', 'equivalente'}
            and all(isinstance(term, str) and 0 < len(term) <= 200 for term in row.values())]


@lru_cache(maxsize=1)
def vocabulary():
    data = json.loads((RESOURCES_DIR / 'search/equivalents-v1.json').read_text(encoding='utf-8'))
    families = []
    seen = set()
    for row in data['families']:
        terms = tuple(dict.fromkeys(query_text(term) for term in row['terms']))
        if (row['language'] not in {'es', 'en', 'pt'} or not row['basis'].strip()
                or len(terms) < 2 or any(not term for term in terms)):
            raise ValueError('Familia de equivalentes inválida.')
        for term in terms:
            if (row['language'], term) in seen:
                raise ValueError('Un término no puede pertenecer a familias diferentes.')
            seen.add((row['language'], term))
        families.append({**row, 'terms': terms})
    return data['version'], tuple(families)


def matches(text, language):
    found = []
    for family in vocabulary()[1]:
        if family['language'] != language:
            continue
        for term in family['terms']:
            for match in re.finditer(r'(?<!\w)' + re.escape(term) + r'(?!\w)', text):
                found.append((match.start(), match.end(), family, term))
    # Preferir expresiones completas; nunca expandir una subcadena accidental.
    selected = []
    for item in sorted(found, key=lambda row: (-(row[1]-row[0]), row[0])):
        if not any(item[0] < other[1] and other[0] < item[1] for other in selected):
            selected.append(item)
    return sorted(selected, key=lambda row: row[0])


@dataclass(frozen=True)
class Group:
    originals: tuple[str, ...]
    options: tuple[str, ...]


@dataclass(frozen=True)
class TopicPlan:
    topic: str
    groups: tuple[Group, ...]
    opaque: bool = False
    reason: str = ''
    provenance: tuple[tuple[str, str, str], ...] = ()
    rejected: tuple[tuple[str, str], ...] = ()

    def audit(self):
        return {'version': vocabulary()[0], 'tema_original': self.topic,
                'grupos': [{'originales': list(group.originals), 'alternativas': list(group.options)} for group in self.groups],
                'conservado_como_texto': self.opaque, 'motivo': self.reason,
                'equivalencias': [{'original': a, 'equivalente': b, 'familia': c} for a, b, c in self.provenance],
                'propuestas_descartadas': [{'termino': a, 'motivo': b} for a, b in self.rejected]}


def _split(text, language):
    protected = matches(text, language)
    boundaries = [match for match in CONNECTOR.finditer(text)
                  if not any(start < match.end() and match.start() < end for start, end, _, _ in protected)]
    parts, end = [], 0
    for match in boundaries[:7]:
        parts.append(text[end:match.start()].strip())
        end = match.end()
    parts.append(text[end:].strip())
    return [part for part in parts if part]


# EXP-B: no derivar plurales por heurística. Solo se admiten variantes
# morfológicas revisadas explícitamente, con la misma exigencia que una
# familia de equivalencias. El mapa se deja vacío en el sandbox: sin revisión
# humana no se emite ninguna variante.
REVIEWED_PLURALS = {}


def _plural_variant(term, language):
    """Devuelve solo una variante morfológica revisada, nunca una derivada.

    La heurística anterior generaba `colombias`, `posconflictos` y `confianzas`
    (nombres propios/abstractos). Sin entrada en REVIEWED_PLURALS se conserva
    el original.
    """
    word = term.strip()
    if not word:
        return None
    return REVIEWED_PLURALS.get((language, word))


def _expand(text, language):
    alternatives, evidence = [text], []
    for start, end, family, term in matches(text, language):
        for equivalent in family['terms']:
            if equivalent != term:
                candidate = text[:start] + equivalent + text[end:]
                if candidate not in alternatives and len(alternatives) < 4:
                    alternatives.append(candidate)
                    evidence.append((term, equivalent, family['id']))
    variant = _plural_variant(text, language)
    if (variant and variant != text and variant not in alternatives
            and len(alternatives) < 4):
        alternatives.append(variant)
        evidence.append((text, variant, 'morph-' + language))
    return alternatives, evidence


def plan_topic(topic, concepts=(), *, language='es', proposals=(), keywords=()):
    topic = query_text(topic)
    if not topic:
        raise ValueError('El plan requiere un tema.')
    rejected = []
    for proposal in proposals[:8]:
        original = query_text(proposal.get('original', ''))
        equivalent = query_text(proposal.get('equivalente', ''))
        grounded = bool(original and re.search(r'(?<!\w)' + re.escape(original) + r'(?!\w)', topic))
        reviewed = any(original in family['terms'] and equivalent in family['terms']
                       for family in vocabulary()[1] if family['language'] == language)
        if not grounded or not reviewed:
            rejected.append((equivalent[:200], 'fuente_no_literal' if not grounded else 'sin_equivalencia_revisada_en_el_idioma'))
    if NEGATION.search(topic):
        return TopicPlan(topic, (Group((topic,), (topic,)),), True, 'negacion_conservada_sin_NOT', rejected=tuple(rejected))
    # No decidir precedencia de una disyunción cuyo contexto ya cambió antes
    # del primer OR, ni de una mezcla AND/OR que el usuario no agrupó.
    disjunctions = list(DISJUNCTION.finditer(topic))
    first_connector = CONNECTOR.search(topic)
    if disjunctions and (re.search(r'\b(?:y|and|e)\b', topic)
                         or first_connector and first_connector.start() < disjunctions[0].start()):
        return TopicPlan(topic, (Group((topic,), (topic,)),), True, 'alcance_disyuntivo_no_verificable', rejected=tuple(rejected))
    if disjunctions:
        chunks = _split(topic, language)
    else:
        literal = build_topic_query(topic, concepts, keywords, GENERAL_SYNTAX)
        chunks = literal.split(' AND ')
        # El clasificador puede separar palabras de un concepto compuesto.
        # No convertir una familia revisada en fragmentos sin significado.
        broken_family = any(not any(re.search(r'(?<!\w)' + re.escape(term) + r'(?!\w)', chunk)
                                        for chunk in chunks)
                            for _, _, _, term in matches(topic, language))
        if len(chunks) == 1 or broken_family:
            chunks = _split(topic, language)
    groups, provenance = [], []
    for chunk in chunks:
        originals = tuple(dict.fromkeys(part.strip() for part in DISJUNCTION.split(chunk) if part.strip()))
        options = list(originals)
        for original in originals:
            variants, evidence = _expand(original, language)
            options.extend(variant for variant in variants if variant not in options)
            provenance.extend(evidence)
        groups.append(Group(originals, tuple(options)))
    return TopicPlan(topic, tuple(groups), provenance=tuple(provenance), rejected=tuple(rejected))


def render_plan(plan, syntax, *, limit=3):
    """Renderiza mediante la política de asignación V1."""
    chains, _ = render_plan_with_trace(plan, syntax, limit=limit)
    return chains


_SIGNATURE_STOPWORDS = set(
    "de del la el las los en para por y e con sobre al a un una "
    "and or in for of the with on ou em o".split()
)


def _signature_tokens(value):
    """Replica la tokenización histórica del detector de contenido."""
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    without_marks = "".join(
        char for char in decomposed if not unicodedata.combining(char)
    )
    tokens = re.findall(r"\w+(?:(?:[./-]\w+)|[+#]+)*", without_marks)
    return tuple(sorted(token for token in tokens if token not in _SIGNATURE_STOPWORDS))


def _surface_key(value):
    """Clave observacional de grafía; no reescribe el texto emitido."""
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    without_marks = "".join(
        char for char in decomposed if not unicodedata.combining(char)
    )
    return "".join(char for char in without_marks if char.isalnum())


def _collision_keys(chain):
    parts = []
    for part in chain.split(" AND "):
        part = part.strip()
        if part and not re.fullmatch(r"[\w.]+:\S+", part):
            parts.append(part)
    content = " AND ".join(parts) if parts else chain
    return _signature_tokens(content), _surface_key(content)


def render_plan_with_trace(plan, syntax, *, limit=3):
    """Asigna cupos con colisiones previas y ronda por grupo.

    El texto original de cada opción se conserva. Las claves normalizadas se
    usan solo para comparar candidatos; no se usan como texto de salida.
    """
    limit = max(1, min(3, limit))
    if plan.opaque:
        chain = plan.topic
        signature, surface = _collision_keys(chain)
        return [chain], [{
            "candidate_order": 0, "group_index": None, "option": chain,
            "chain": chain, "legacy_signature": list(signature),
            "surface_key": surface, "collision_of": None,
            "collision_type": None, "status": "emitted",
        }]
    operators = syntax.get('operadores', {})
    joiner = ' AND ' if operators.get('AND') else ' '
    if operators.get('OR') and syntax.get('parentesis'):
        chain = joiner.join('(' + ' OR '.join(group.options) + ')' if len(group.options) > 1
                            else group.options[0] for group in plan.groups)
        if len(chain) > 7800:
            # Reservar espacio para filtros sin cortar conceptos originales.
            chain = joiner.join('(' + ' OR '.join(group.originals) + ')' if len(group.originals) > 1
                                else group.originals[0] for group in plan.groups)
        signature, surface = _collision_keys(chain)
        return [chain], [{
            "candidate_order": 0, "group_index": None, "option": chain,
            "chain": chain, "legacy_signature": list(signature),
            "surface_key": surface, "collision_of": None,
            "collision_type": None, "status": "emitted",
        }]
    required = 1
    for group in plan.groups:
        required *= len(group.originals)
    if required > limit:
        chain = plan.topic
        signature, surface = _collision_keys(chain)
        return [chain], [{
            "candidate_order": 0, "group_index": None, "option": chain,
            "chain": chain, "legacy_signature": list(signature),
            "surface_key": surface, "collision_of": None,
            "collision_type": None, "status": "emitted",
            "note": "required_original_combinations_exceed_limit",
        }]
    combinations = list(product(*(group.originals for group in plan.groups)))
    candidates = [
        {"parts": parts, "group_index": None, "option": None, "kind": "original"}
        for parts in combinations
    ]
    base = combinations[0]
    # Round-robin: primera alternativa de cada grupo antes de una segunda.
    group_alternatives = [
        [option for option in group.options if option not in group.originals]
        for group in plan.groups
    ]
    max_alternatives = max(
        (len(options) for options in group_alternatives), default=0
    )
    for round_index in range(max_alternatives):
        for index, alternatives in enumerate(group_alternatives):
            if round_index >= len(alternatives):
                continue
            option = alternatives[round_index]
            candidate = base[:index] + (option,) + base[index + 1:]
            if not any(row["parts"] == candidate for row in candidates):
                candidates.append({
                    "parts": candidate, "group_index": index,
                    "option": option, "kind": "alternative",
                    "round_index": round_index + 1,
                })

    chains = []
    trace = []
    seen_legacy = {}
    seen_surface = {}
    seen_exact = {}
    for order, candidate in enumerate(candidates):
        chain = joiner.join(candidate["parts"])
        signature, surface = _collision_keys(chain)
        exact_duplicate = chain in seen_exact
        legacy_collision = seen_legacy.get(signature)
        surface_collision = seen_surface.get(surface)
        collision_type = (
            "legacy_content_signature" if legacy_collision is not None
            else "surface_normalization" if surface_collision is not None
            else "exact_string" if exact_duplicate
            else None
        )
        collision_of = (
            legacy_collision if legacy_collision is not None
            else surface_collision if surface_collision is not None
            else seen_exact.get(chain) if exact_duplicate
            else None
        )
        if collision_type:
            status = "discarded_collision_before_capacity"
        elif len(chains) >= limit:
            status = "not_emitted_capacity"
        else:
            status = "emitted"
            chains.append(chain)
        trace.append({
            "candidate_order": order,
            "kind": candidate["kind"],
            "round_index": candidate.get("round_index"),
            "group_index": candidate["group_index"],
            "option": candidate["option"],
            "chain": chain,
            "legacy_signature": list(signature),
            "surface_key": surface,
            "collision_of": collision_of,
            "collision_type": collision_type,
            "status": status,
        })
        if not collision_type:
            if signature not in seen_legacy:
                seen_legacy[signature] = order
            if surface not in seen_surface:
                seen_surface[surface] = order
            if chain not in seen_exact:
                seen_exact[chain] = order
    return chains, trace


def plan_notes(plan, syntax):
    notes = []
    if plan.reason == 'negacion_conservada_sin_NOT':
        notes.append('La negación temática se conserva como texto; no se garantiza su aplicación como exclusión del buscador.')
    elif plan.opaque:
        notes.append('Se conserva el texto porque no se puede verificar el alcance de las alternativas sin asumir una precedencia.')
    required = 1
    for group in plan.groups:
        required *= len(group.originals)
    grouped = syntax.get('operadores', {}).get('OR') and syntax.get('parentesis')
    if required > 3 and not grouped:
        notes.append('Las alternativas originales exceden tres combinaciones; se conserva el tema completo sin garantizar interpretación booleana.')
    if len(plan.groups) > 1 and not syntax.get('operadores', {}).get('AND'):
        notes.append('La plataforma no declara AND; se conservan los conceptos como texto sin garantizar su intersección.')
    return ' '.join(notes)


def interpretation_topics(topic, interpretations):
    """Supuestos separados únicamente tras cerrar aclaraciones; nunca cobertura.

    Exigir todas las palabras de contenido evita sustituir el tema por un
    sentido que pierda población, propósito o modificadores ya conocidos.
    """
    topic = query_text(topic)
    if NEGATION.search(topic):
        return [(topic, '')]
    noise = set('de del la el las los en para por y e con sobre al a un una and or in for of the with on em o ou'.split())
    required = set(topic.split()) - noise
    result = []
    for interpretation in interpretations[:3]:
        candidate = query_text(interpretation)
        if (not candidate or len(candidate) > 300 or NEGATION.search(candidate)
                or not required or not required <= set(candidate.split())):
            continue
        if candidate not in {row[0] for row in result}:
            result.append((candidate, interpretation))
    return result or [(topic, '')]
