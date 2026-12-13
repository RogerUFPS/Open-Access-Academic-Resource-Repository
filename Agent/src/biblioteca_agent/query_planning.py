"""Planes extractivos y equivalentes revisados; sin autoridad sobre el catálogo.

Una propuesta del LLM no es evidencia de equivalencia. Solo se admite dentro
de una familia explícita en el idioma del usuario. Similitud E5, títulos y
ejemplos RAG nunca habilitan términos nuevos en este módulo.
"""
from dataclasses import dataclass
from functools import lru_cache
from itertools import product, zip_longest
import json
import re

from .boolean_query import BOOLEAN_OPERATORS, explicit_boolean, format_boolean
from .config import RESOURCES_DIR
from .interpretation import SEARCH_REQUEST
from .search import build_topic_query
from .text import query_text
from .thesaurus import labels_and_relations

GENERAL_SYNTAX = {'operadores': dict.fromkeys(BOOLEAN_OPERATORS, True), 'parentesis': True}
MIN_QUERY_TERMS = 8
TERM_STOPWORDS = set(
    'a al de del en entre para por sobre y e o con el la los las un una in of the for and or ou '
    'with from to em com que como about busca buscar find search procure '
    'articulo articulos estudio estudios literatura article articles paper papers artigos'.split()
)
NEGATION = re.compile(r'\b(?:sin|no|not|without|excepto|except|excluding|excluyendo|sem|nao)\b')
EXCLUSION = re.compile(
    r'\s+(?:(?:pero\s+)?no\s+(?:sean\s+)?sobre|que\s+no\s+sean\s+sobre|'
    r'excluyendo|excepto|excluding|except|and\s+not)\s+'
)
DISJUNCTION = re.compile(r'\s+(?:o|or|ou)\s+')
CONNECTOR = re.compile(r'\s+(?:mediante|a traves de|por meio de|using|through|via|con|with|com|en|in|em|para|for|y|and|e)\s+')
NUMERIC_RANGE = re.compile(r'\b\d+\s+(?:y|a|and|to)\s+\d+\b')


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
        expansion_anchors = tuple(query_text(term) for term in row.get('expand_from', terms))
        if (row['language'] not in {'es', 'en', 'pt'} or not row['basis'].strip()
                or len(terms) < 2 or any(not term for term in terms)
                or not expansion_anchors or not set(expansion_anchors) <= set(terms)):
            raise ValueError('Familia de equivalentes inválida.')
        for term in terms:
            if (row['language'], term) in seen:
                raise ValueError('Un término no puede pertenecer a familias diferentes.')
            seen.add((row['language'], term))
        families.append({**row, 'surface_terms': tuple(dict.fromkeys(row['terms'])),
                         'terms': terms, 'expand_from': expansion_anchors})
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
    english: tuple[str, ...] = ()


@dataclass(frozen=True)
class TopicPlan:
    topic: str
    groups: tuple[Group, ...]
    opaque: bool = False
    reason: str = ''
    provenance: tuple[tuple[str, str, str], ...] = ()
    rejected: tuple[tuple[str, str], ...] = ()
    exclusion: str = ''
    related: tuple[tuple[str, str], ...] = ()
    expression: tuple[str, ...] = ()

    def audit(self):
        return {'version': vocabulary()[0], 'tema_original': self.topic,
                'grupos': [{'originales': list(group.originals), 'alternativas': list(group.options),
                            'equivalentes_en_ingles': list(group.english)} for group in self.groups],
                'conservado_como_texto': self.opaque, 'motivo': self.reason,
                'equivalencias': [{'original': a, 'equivalente': b, 'familia': c} for a, b, c in self.provenance],
                'propuestas_descartadas': [{'termino': a, 'motivo': b} for a, b in self.rejected],
                'exclusion': self.exclusion,
                'expresion_booleana': list(self.expression),
                'relacionados': [{'termino': term, 'fuente': source} for term, source in self.related]}


def _split(text, language):
    protected = [(start, end) for start, end, _, _ in matches(text, language)]
    protected.extend(match.span() for match in NUMERIC_RANGE.finditer(text))
    boundaries = [match for match in CONNECTOR.finditer(text)
                  if not any(start < match.end() and match.start() < end for start, end in protected)]
    parts, end = [], 0
    for match in boundaries[:7]:
        parts.append(text[end:match.start()].strip())
        end = match.end()
    parts.append(text[end:].strip())
    return [part for part in parts if part]


def _expand(text, language):
    alternatives, evidence = [text], []
    for start, end, family, term in matches(text, language):
        if term not in family['expand_from']:
            continue
        for equivalent in family['terms']:
            if equivalent != term:
                if end < len(text) and _term_key(equivalent) == _term_key(term):
                    continue
                candidate = text[:start] + equivalent + text[end:]
                if candidate not in alternatives and len(alternatives) < 8:
                    alternatives.append(candidate)
                    evidence.append((term, equivalent, family['id']))
    return alternatives, evidence


def plan_topic(topic, concepts=(), *, language='es', proposals=(), keywords=(),
               use_thesaurus=False, allow_english=False):
    explicit = explicit_boolean(topic)
    if explicit:
        expression = tuple(part if part in (*BOOLEAN_OPERATORS, '(', ')') else query_text(part)
                           for part in explicit)
        if all(expression):
            return TopicPlan(topic, (), expression=expression)
    topic = query_text(topic)
    if not topic:
        raise ValueError('El plan requiere un tema.')
    rejected = []
    for proposal in proposals[:8]:
        original = query_text(proposal.get('original', ''))
        equivalent = query_text(proposal.get('equivalente', ''))
        grounded = bool(original and re.search(r'(?<!\w)' + re.escape(original) + r'(?!\w)', topic))
        reviewed = any(original in family['expand_from'] and equivalent in family['terms']
                       for family in vocabulary()[1] if family['language'] == language)
        if not grounded or not reviewed:
            rejected.append((equivalent[:200], 'fuente_no_literal' if not grounded else 'sin_equivalencia_revisada_en_el_idioma'))
    exclusion = ''
    parts = EXCLUSION.split(topic, maxsplit=1)
    if (len(parts) == 2 and not NEGATION.search(parts[1])
            and not re.search(r'\b(?:y|and|e)\b', parts[1])):
        topic, exclusion = parts
    if NEGATION.search(topic):
        return TopicPlan(topic, (Group((topic,), (topic,)),), True, 'negacion_conservada_sin_NOT',
                         rejected=tuple(rejected), exclusion=exclusion)
    # No decidir precedencia de una disyunción cuyo contexto ya cambió antes
    # del primer OR, ni de una mezcla AND/OR que el usuario no agrupó.
    disjunctions = list(DISJUNCTION.finditer(topic))
    first_connector = CONNECTOR.search(topic)
    if disjunctions and (re.search(r'\b(?:y|and|e)\b', topic)
                         or first_connector and first_connector.start() < disjunctions[0].start()):
        return TopicPlan(topic, (Group((topic,), (topic,)),), True, 'alcance_disyuntivo_no_verificable',
                         rejected=tuple(rejected), exclusion=exclusion)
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
        broken_range = any(not any(match.group() in chunk for chunk in chunks)
                           for match in NUMERIC_RANGE.finditer(topic))
        if len(chunks) == 1 or broken_family or broken_range:
            chunks = _split(topic, language)
    groups, provenance, related = [], [], []
    for chunk in chunks:
        # «Como X» en un grupo separado expresa el rol X, no una frase literal
        # que deba copiarse al índice. El término que le da sentido se conserva.
        chunk = re.sub(r'^(?:(?:especialmente|principalmente)\s+(?:en|para)|desde(?: una perspectiva)?|'
                       r'como|mediante|con|aplicad[oa]s? (?:a|al)|a traves de|por meio de|using|through|via)'
                       r'\s+(?=\S)', '', chunk)
        chunk = re.sub(r'\s+especialmente$', '', chunk)
        originals = tuple(dict.fromkeys(part.strip() for part in DISJUNCTION.split(chunk) if part.strip()))
        options = list(originals)
        translations = []
        for original in originals:
            variants, evidence = _expand(original, language)
            options.extend(variant for variant in variants if variant not in options)
            provenance.extend(evidence)
            if use_thesaurus:
                equivalents, neighbors = labels_and_relations(original, language)
                for candidate, source in equivalents:
                    if candidate not in options and len(options) < 8:
                        options.append(candidate)
                        provenance.append((original, candidate, source))
                related.extend(neighbors)
                if language == 'es' and allow_english:
                    bilingual, _ = labels_and_relations(original, language, allow_english=True)
                    translation = next((row for row in bilingual if row not in equivalents), None)
                    if translation:
                        candidate, source = translation
                        translations.append((original, candidate, source))
        complete = translations if len(translations) == len(originals) else []
        provenance.extend(complete)
        groups.append(Group(originals, tuple(options), tuple(row[1] for row in complete)))
    search_terms = {_term_key(term) for group in groups for term in group.options}
    suggestions = tuple(dict.fromkeys((term, source) for term, source in related
                                      if _term_key(term) not in search_terms))[:3]
    return TopicPlan(topic, tuple(groups), provenance=tuple(provenance), rejected=tuple(rejected),
                     exclusion=exclusion, related=suggestions)


def _term_key(part):
    term = query_text(part)
    if SEARCH_REQUEST.match(term):
        return ()
    # No ganar capacidad con simples cambios de número de la misma expresión.
    return tuple(
        word[:-2] if re.search(r'(?:al|ar|or|on)es$', word)
        else word[:-1] if len(word) >= 5 and re.search(r'[aeiou]s$', word)
        else word
        for word in term.split() if word not in TERM_STOPWORDS
    )


def term_count(chain):
    """Cuenta operandos temáticos en la cadena renderizada, antes de añadir filtros."""
    tokens = explicit_boolean(chain)
    if not tokens:
        return int(bool(_term_key(chain)))
    polarity = [True]
    negate = False
    keys = set()
    for token in tokens:
        if token == 'NOT':
            negate = not negate
        elif token == '(':
            polarity.append(polarity[-1] != negate)
            negate = False
        elif token == ')':
            polarity.pop()
        elif token not in ('AND', 'OR'):
            if polarity[-1] != negate:
                keys.add(_term_key(token))
            negate = False
    return len(keys - {()})


def _unique_options(group):
    options = list(group.originals)
    seen = {_term_key(term) for term in options}
    for term in group.options:
        key = _term_key(term)
        if key and key not in seen:
            seen.add(key)
            options.append(term)
    return options


def render_plan(plan, syntax, *, limit=3, minimum_terms=0):
    """No truncar alternativas del usuario para hacer sitio a sinónimos."""
    limit = max(1, min(3, limit))
    operators = syntax.get('operadores', {})
    if plan.expression:
        if (any(term in BOOLEAN_OPERATORS and not operators.get(term) for term in plan.expression)
                or '(' in plan.expression and not syntax.get('parentesis')):
            return []
        chain = format_boolean(plan.expression)
        return [chain] if term_count(chain) >= minimum_terms else []
    if SEARCH_REQUEST.match(plan.topic) or any(
            SEARCH_REQUEST.match(term) or not term_count(term)
            for group in plan.groups for term in group.originals):
        return []
    if plan.opaque:
        return [] if minimum_terms else [plan.topic]
    if minimum_terms and len(plan.groups) > 1 and not operators.get('AND'):
        return []
    joiner = ' AND ' if operators.get('AND') else ' '
    complete_english = not plan.exclusion and all(group.english for group in plan.groups)
    if operators.get('OR') and syntax.get('parentesis'):
        alternatives = []
        for group in plan.groups:
            options = (*group.options, *group.english) if complete_english else group.options
            alternatives.append(_unique_options(Group(group.originals, options)) if minimum_terms else
                                tuple(dict.fromkeys(options)))
        chain = joiner.join('(' + ' OR '.join(options) + ')' if len(options) > 1
                            else options[0] for options in alternatives)
        if len(chain) > 7800:
            # Reservar espacio para filtros sin cortar conceptos originales.
            chain = joiner.join('(' + ' OR '.join(group.originals) + ')' if len(group.originals) > 1
                                else group.originals[0] for group in plan.groups)
        return [chain] if term_count(chain) >= minimum_terms else []
    required = 1
    for group in plan.groups:
        required *= len(group.originals)
    if required > limit:
        return [] if minimum_terms else [plan.topic]
    combinations = list(product(*(group.originals for group in plan.groups)))
    if minimum_terms and any(term_count(joiner.join(parts)) < minimum_terms for parts in combinations):
        return []
    base = combinations[0]
    if complete_english:
        translated = tuple(tuple(dict.fromkeys(group.english)) for group in plan.groups)
        if len(combinations) + required <= limit:
            combinations.extend(candidate for candidate in product(*translated) if candidate not in combinations)
    # Variar grupos diferentes antes de gastar el cupo en combinaciones.
    options_by_group = [_unique_options(group)[len(group.originals):] for group in plan.groups]
    for alternatives in zip_longest(*options_by_group):
        for index, option in enumerate(alternatives):
            if option is None:
                continue
            candidate = base[:index] + (option,) + base[index+1:]
            if candidate not in combinations:
                combinations.append(candidate)
    chains = dict.fromkeys(joiner.join(parts) for parts in combinations)
    return [chain for chain in chains if term_count(chain) >= minimum_terms][:limit]


def render_recommendation(plan, syntax, *, limit=3):
    """Ocho es la meta; si no es viable, conserva el mejor plan fiel más corto."""
    if plan.reason == 'alcance_disyuntivo_no_verificable':
        return []
    if len(plan.groups) > 1 and not syntax.get('operadores', {}).get('AND'):
        return []
    if (not (syntax.get('operadores', {}).get('OR') and syntax.get('parentesis'))
            and any(len(group.originals) > 1 for group in plan.groups)):
        required = 1
        for group in plan.groups:
            required *= len(group.originals)
        if required > limit:
            return []
    chains = render_plan(plan, syntax, limit=limit, minimum_terms=MIN_QUERY_TERMS)
    if not chains:
        chains = render_plan(plan, syntax, limit=limit)
    operators = syntax.get('operadores', {})
    if plan.exclusion and operators.get('AND') and operators.get('NOT'):
        terms = DISJUNCTION.split(plan.exclusion)
        if len(terms) > 1 and operators.get('OR') and syntax.get('parentesis'):
            return [f"{chain} AND NOT ({' OR '.join(terms)})" for chain in chains]
        # NOT (A OR B) es equivalente a NOT A AND NOT B y no exige paréntesis.
        suffix = ''.join(f' AND NOT {term}' for term in terms)
        return [chain + suffix for chain in chains]
    return chains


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
    operators = syntax.get('operadores', {})
    if plan.exclusion and not (operators.get('AND') and operators.get('NOT')):
        notes.append('Exclusión solicitada no aplicada por la sintaxis: ' + plan.exclusion + '.')
    if plan.related:
        notes.append('Temas relacionados para explorar por separado: ' + '; '.join(term for term, _ in plan.related) + '.')
    return ' '.join(notes)
