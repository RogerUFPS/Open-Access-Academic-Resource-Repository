"""Menciones y conservación extractiva del tema, sin ids ni proveedores fijos."""
import re

from .boolean_query import BOOLEAN_OPERATORS, explicit_boolean, format_boolean
from .text import folded_text, normalize_text, query_text


SEARCH_REQUEST = re.compile(
    r'^(?:por favor[,\s]+|please[,\s]+)?'
    r'(?:busca(?:me)?|muestrame|dame|encuentra|show me|procure|busque|encontre|mostre|'
    r'(?:buscar|search|find)(?=\s+(?:sobre|acerca de|about|for|'
    r'(?:(?:recent|academic|scholarly)\s+)?(?:articles?|papers?|studies))\b))\s+'
)
PUBLICATION_REQUEST = re.compile(
    r'^(?:(?:que|cuales|en que|en cuales)\s+)?'
    r'(?:bases de datos|repositorios|plataformas|revistas(?: cientificas| academicas)?)\s+'
    r'(?:tienen informacion|puedo consultar(?: investigaciones)?|con revistas|que hablen|que traten)\s+'
    r'(?:sobre|de|acerca de)\s+'
)
RESOURCE_INTENT = re.compile(
    r'\b(?:cadena(?: de busqueda)?|bases de datos|repositorios|(?:revistas|articulos|documentos) '
    r'(?:cientificos|cientificas|academicas|indexados)|fuentes confiables|papers relacionados)\b'
)
INDEX_NAMES = r'(?:scielo|scopus|web of science|doaj|openalex|google scholar|dialnet|pubmed|redalyc|latindex)'
INDEX_SCOPE = re.compile(
    rf'\s+(?:(?:indexad[oa]s?|publicad[oa]s?|indexed|published)\s+)?(?:en|in|em|para|using)\s+{INDEX_NAMES}'
    rf'(?:\s*(?:,|y\b|o\b|and\b|or\b|e\b)\s*(?:(?:en|in|em)\s+)?{INDEX_NAMES})*\b'
)
SPANISH_FRAMING = (
    r'^(?:para (?:un|una|mi) (?:trabajo universitario|tesis|proyecto)|'
    r'estoy (?:haciendo|preparando) (?:una|mi) tesis)[,\s]+(?:y\s+)?',
    r'^(?:quisiera|recomiendame|ayudame a|investiga|explicame)\s+',
    r'^(?:encontrar|buscar|consultar|estudiar|investigar|saber|conocer)(?:\s+el\s+tema\s+de)?\s+',
    r'^(?:una\s+)?(?:buena\s+)?busqueda(?: academica)?\s+(?:para\s+)?',
    r'^(?:informacion(?: cientifica)?(?: y actualizada)?|mas)\s+(?=sobre\b|acerca de\b)',
    r'^(?:articulos?\s+indexados?|(?:documentos?|articulos?|revistas?)\s+(?:cientific[oa]s?|academicas?)|'
    r'papers?(?:\s+relacionados)?|fuentes confiables(?:\s+para)?)(?:\s+(?:sobre|con|acerca de|de))?\s+',
    r'^(?:cuales son|cual es|que relacion existe entre|(?:la\s+)?relacion entre|'
    r'(?:el\s+)?tema de|relacionad[oa]s? con|como afecta(?:n)?)\s+',
)


def requests_search_string(prompt):
    text = folded_text(prompt).strip(' ¿?¡!.,')
    framing = re.split(r'\b(?:sobre|acerca de|para estudiar|relacionados con)\b', text, maxsplit=1)
    return bool(PUBLICATION_REQUEST.match(text) or INDEX_SCOPE.search(text)
                or len(framing) > 1 and RESOURCE_INTENT.search(framing[0]))


def program_mentions(text, programs):
    source = folded_text(text).replace('ñ', 'n')
    mentions = []
    for program in programs:
        name = program.get('nombre_normalizado') or normalize_text(program['nombre'])
        for match in re.finditer(r'(?<!\w)' + re.escape(name) + r'(?!\w)', source):
            prefix = source[:match.start()]
            population = re.search(r'\b(?:personal|estudiantes?|alumnos?|profesionales?|pacientes?|docentes?|students?|staff|professionals?)\s+(?:de|en|of|in)\s*$', prefix)
            destination = re.search(r'\b(?:para|for|' + ('en|in|' if len(name.split()) > 1 else '') + r'programa de|carrera de)\s*(?:(?:el programa de|la carrera de|the program of)\s+)?$', prefix)
            header = not prefix.strip() and source[match.end():].lstrip().startswith(':')
            excluded = re.search(r'\b(?:no|excepto|except|not|excluye|excluir)\s+(?:(?:para|for|en|in)\s+)?$', prefix)
            role = 'excluido' if excluded else 'poblacion' if population else 'destinatario' if destination or header else 'tema'
            start = excluded.start() if excluded else destination.start() if destination and role == 'destinatario' else match.start()
            end = match.end() + (len(source[match.end():]) - len(source[match.end():].lstrip()) + 1 if header else 0)
            mentions.append({'id': program.get('id'), 'rol': role, 'inicio': start, 'fin': end,
                             'texto': source[start:end]})
    return mentions


def clean_topic(topic, programs, claims):
    tokens = explicit_boolean(topic)
    if not tokens:
        folded = folded_text(topic)
        framing = SEARCH_REQUEST.match(folded)
        if framing and len(folded) == len(topic):
            tokens = explicit_boolean(topic[framing.end():])
    if tokens:
        # Mantener los operadores y su precedencia al limpiar cada operando.
        parts = [token if token in (*BOOLEAN_OPERATORS, '(', ')')
                 else clean_topic(token, programs, claims) for token in tokens]
        if all(parts):
            return format_boolean(parts)
    text = folded_text(topic)
    mentions = program_mentions(topic, programs)
    for mention in sorted(mentions, key=lambda m: m['inicio'], reverse=True):
        if mention['rol'] in {'destinatario', 'excluido'}:
            text = text[:mention['inicio']] + ' ' + text[mention['fin']:]
    text = INDEX_SCOPE.sub(' ', text)
    text = re.sub(rf'^{INDEX_NAMES}\s*:\s*', '', text)
    text = re.sub(r'\s*,?\s+pero que sean investigaciones sobre\s+', ' en ', text)
    text = re.sub(r'(?:\s*[,;]\s*|\s+)(?:preferiblemente\s+)?en\s+(?:articulos?\s+)?de acceso abierto\b', ' ', text)
    text = re.sub(r'\s+(?:in open access|em acesso aberto)\s*$', ' ', text)
    text = re.sub(r'(?:\s*[,;]\s*|\s+)(?:(?:usando|con)\s+investigaciones de\s+|de\s+|en\s+)?'
                  r'(?:los ultimos años|the last few years|nos ultimos anos)\b', ' ', text)
    text = ' '.join(text.split()).strip(' ,;:.¿?¡!')
    prefixes = (
        SEARCH_REQUEST,
        r'^(?:ahora sobre|now about|agora sobre)\s+',
        r'^(?:ahora\s+)?(?:busco|necesito|quiero|deseo|investigo|quero|preciso|gostaria de|i need|i want|looking for)\s+',
        PUBLICATION_REQUEST,
        *SPANISH_FRAMING,
        r'^(?:(?:que|cuales)\s+)?plataformas?\s+(?:con revistas sobre|tienen revistas sobre|para investigar)\s+',
        r'^(?:donde|where)\s+(?:(?:puedo|can i)\s+)?(?:encuentro|encontrar|buscar|investigar|find|search)\s+',
        r'^(?:(?:recent|academic|scholarly)\s+)?(?:research|studies|articles?|papers?)\s+(?:(?:on|about|of)\s+)?',
        r'^(?:investigaciones|investigacion|estudios|estudos|trabajos|literatura|articulos?|evidencia(?: reciente)?|'
        r'bibliografia|artigos|pesquisas)\s+(?:(?:sobre|acerca de|de)\s+)?',
        r'^(?:que\s+)?(?:sobre|acerca de|about|on|for)\s+',
    )
    while True:
        old = text
        for pattern in prefixes:
            text = re.sub(pattern, '', text)
        if text == old:
            break
    # Retirar filtros después de la fórmula de petición mantiene juntas
    # expresiones como «artículos científicos sobre» al limpiarlas.
    evidence_by_filter = {}
    for claim in claims:
        evidence_by_filter.setdefault(claim.id, set()).add(folded_text(claim.evidencia))
    for evidence in evidence_by_filter.values():
        literals = '|'.join(re.escape(value) for value in sorted(evidence, key=lambda value: (-len(value), value)))
        item = (r'(?<!\w)(?:(?:publicados?|publicadas?|published|idiomas?|languages?)\s*:?\s*)?'
                r'(?:(?:en|in|em|entre|between)\s+)?(?:' + literals + r')(?!\w)')
        # Quitar también el conector interno de la lista, sin tocar OR temáticos.
        coordination = r'(?:\s*,\s*(?:(?:y|e|and|o|or|ou)\s+)?|\s+(?:y|e|and|o|or|ou)\s+)'
        text = re.sub(item + r'(?:' + coordination + item + r')*', ' ', text)
    text = re.sub(r'[,;?¿]\s*(?:(?:que|cual) plataforma.*|por favor|please)\s*[?.]*$', '', text)
    # El primer separador de una enumeración también representa una conjunción.
    text = re.sub(r',\s+(?=\w[^.!?]*\s(?:y|and|e)\s)', ' y ', text)
    tokens = query_text(text).split()
    connectors = set('a al de del en entre para por sobre y e o con el la los las in for and or ou with from to em com'.split())
    while tokens and tokens[0] in connectors:
        tokens.pop(0)
    while tokens and tokens[-1] in connectors:
        tokens.pop()
    return ' '.join(tokens)


def conserved_topic(source, proposed, programs, claims):
    """No aceptar una reducción de palabras significativas ni de símbolos técnicos."""
    extracted = clean_topic(source, programs, claims)
    if explicit_boolean(extracted):
        return extracted
    proposed = clean_topic(proposed, programs, claims)
    noise = set('de del la el las los en para por y e con sobre al a un una and or in for of the with on em'.split())
    required = set(extracted.split()) - noise
    actual = set(proposed.split()) - noise
    return proposed if required == actual else extracted
