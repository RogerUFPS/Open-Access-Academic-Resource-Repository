"""Menciones y conservación extractiva del tema, sin ids ni proveedores fijos."""
import re

from .text import folded_text, normalize_text, query_text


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
    text = folded_text(topic)
    mentions = program_mentions(topic, programs)
    for mention in sorted(mentions, key=lambda m: m['inicio'], reverse=True):
        if mention['rol'] in {'destinatario', 'excluido'}:
            text = text[:mention['inicio']] + ' ' + text[mention['fin']:]
    # La evidencia se retira con su introductor, evitando dejar «publicados desde».
    for claim in sorted(claims, key=lambda c: len(c.evidencia), reverse=True):
        evidence = folded_text(claim.evidencia)
        text = re.sub(r'(?<!\w)(?:(?:publicados?|publicadas?|published|idiomas?|languages?)\s*:?\s*)?(?:(?:en|in|em|entre|between)\s+)?' + re.escape(evidence) + r'(?!\w)', ' ', text)
    text = ' '.join(text.split()).strip(' ,;:.¿?¡!')
    prefixes = (
        r'^(?:ahora\s+)?(?:busco|necesito|quiero|deseo|investigo|i need|i want|looking for)\s+',
        r'^(?:(?:que|cuales)\s+)?plataformas?\s+(?:con revistas sobre|tienen revistas sobre|para investigar)\s+',
        r'^(?:donde|where)\s+(?:(?:puedo|can i)\s+)?(?:encuentro|encontrar|buscar|investigar|find|search)\s+',
        r'^(?:investigaciones|investigacion|estudios|literatura|articulos|evidencia(?: reciente)?|bibliografia|research|studies|articles|papers|artigos)\s+(?:(?:sobre|acerca de|on|about|de)\s+)?',
        r'^investigar\s+(?:sobre\s+)?',
        r'^(?:que\s+)?(?:sobre|acerca de|about|on)\s+',
    )
    while True:
        old = text
        for pattern in prefixes:
            text = re.sub(pattern, '', text)
        if text == old:
            break
    text = re.sub(r'[,;?¿]\s*(?:(?:que|cual) plataforma.*|por favor|please)\s*[?.]*$', '', text)
    tokens = query_text(text).split()
    connectors = set('a al de del en entre para por sobre y e o con el la los las in for and with from to'.split())
    while tokens and tokens[0] in connectors:
        tokens.pop(0)
    while tokens and tokens[-1] in connectors:
        tokens.pop()
    return ' '.join(tokens)


def conserved_topic(source, proposed, programs, claims):
    """No aceptar una reducción de palabras significativas ni de símbolos técnicos."""
    extracted = clean_topic(source, programs, claims)
    proposed = clean_topic(proposed, programs, claims)
    noise = set('de del la el las los en para por y e con sobre al a un una and or in for of the with on em'.split())
    required = set(extracted.split()) - noise
    actual = set(proposed.split()) - noise
    return proposed if required == actual else extracted
