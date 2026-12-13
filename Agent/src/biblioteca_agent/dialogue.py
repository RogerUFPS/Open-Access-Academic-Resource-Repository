"""Transiciones de consulta; nunca se vuelve a interpretar todo el historial."""
import re
from .text import normalize_text


def declines_clarification(prompt):
    text = normalize_text(prompt)
    return bool(re.search(
        r'\b(?:no (?:quiero|deseo|voy a) (?:precisar|aclarar|responder|dar mas)|'
        r'(?:sin|no mas) (?:mas )?preguntas|(?:opciones|busqueda|cadenas) generales|'
        r'(?:do not|dont|don t) (?:ask|want to clarify)|no more questions|general options|'
        r'nao (?:quero esclarecer|mais perguntas)|opcoes gerais)\b', text))


def uncertain_reply(prompt):
    return bool(re.fullmatch(
        r'(?:no se(?: todavia)?|no estoy segur[oa](?: .*)?|aun no se|'
        r'todavia no (?:se|lo tengo claro)|no tengo claro.*|todavia no tengo claro.*|'
        r'i (?:do not|don t) know|not sure|nao sei|nao tenho certeza)',
        normalize_text(prompt)))


def chosen_interpretation(prompt, state):
    if not state or not state.aclaracion_pendiente or state.aspectos_preguntados[-1:] != ["sentido"]:
        return ""
    text = normalize_text(prompt)
    if re.search(r"\b(?:no|not|nao|sin|without|sem)\b", text):
        return ""
    reply = re.sub(r"^(?:me refiero a|me interesan?|se trata de|i mean|refiro me a)\s+", "", text)
    matches = [option for option in state.interpretaciones_pendientes
               if f" {normalize_text(option)} " in f" {reply} "]
    if len(matches) != 1:
        return ""
    option = normalize_text(matches[0])
    return matches[0] if reply == option or reply != text and reply.startswith(option + " ") else ""


def resolve_turn(prompt, previous_topic, intent, claims, previous_claims, definitions, pending=False):
    text = normalize_text(prompt)
    removed, filter_words = set(), set()
    deletion = bool(re.search(r"\b(?:sin|quita|quitar|elimina|eliminar|cualquier|without|remove|any)\b", text))
    if deletion:
        for definition in definitions:
            labels = {normalize_text(definition['nombre']), normalize_text(definition['clave']).replace('_', ' ')}
            labels.update(word for word in normalize_text(definition['nombre']).split() if len(word) >= 4)
            if definition['clave'] == 'idioma':
                labels.update({'idioma', 'idiomas', 'language', 'languages'})
            if definition['tipo'] == 'rango_anios':
                labels.update({'fecha', 'fechas', 'periodo', 'year', 'years', 'date', 'dates', 'anio', 'anos'})
            filter_words.update(word for label in labels for word in label.split())
            if any(label in text for label in labels):
                removed.add(definition['id'])
    residual = text
    for claim in claims:
        residual = residual.replace(normalize_text(claim.evidencia), ' ')
    connectors = set('y e and ahora solo solamente unicamente only apenas somente en in em entre de del al el la los las con por favor quiero necesito que sean publicados publicadas published sin restriccion restricciones idioma idiomas language languages conserva conservar mismo misma tema todos todas cualquier quita quitar elimina eliminar filtro filtros a partir desde hasta remove without any restriction restrictions keep same topic'.split()) | filter_words
    filter_only = bool(previous_topic and (claims or removed) and set(residual.split()) <= connectors)
    independent = bool(re.search(r'\b(?:busco|investigo|investigar|investigaciones|literatura|research|looking)\b', text)) and not filter_only
    marker = bool(re.match(r'^(?:y|e|and|ademas|tambien|ahora|solo|solamente|unicamente|pero|mejor|lo mismo|esas|esos)\b', text))
    follow = bool(previous_topic and not independent and (filter_only or marker and intent.es_seguimiento or intent.operacion in {'refinar', 'filtros'}))
    if intent.operacion == 'nueva' and not filter_only:
        follow = False
    # Una respuesta a la pregunta pendiente no necesita «y/ahora» ni repetir
    # el tema. Una búsqueda autónoma explícita conserva su prioridad.
    if (previous_topic and pending and intent.tipo == 'buscar_literatura' and intent.operacion != 'nueva'
            and (not independent or intent.operacion in {'refinar', 'filtros'})):
        follow = True
    if previous_topic and pending and (declines_clarification(prompt) or uncertain_reply(prompt)):
        follow = True
    if follow:
        overridden = {c.id for c in claims} | removed
        claims = [c for c in previous_claims if c.id not in overridden] + claims
        if filter_only or intent.operacion == 'filtros':
            intent.tema = previous_topic
            intent.conceptos = []
            intent.areas_implicitas = []
            intent.areas_ambiguas = []
            intent.evidencias_areas = {}
            intent.tipo = 'buscar_literatura'
    intent.es_seguimiento = follow
    return claims, follow, removed


def clarification_topic(previous, prompt, proposed, programs, claims, refusal=False):
    """Añadir solo evidencia del turno, sin perder restricciones anteriores."""
    from .interpretation import clean_topic
    if refusal:
        return previous
    # Respuestas sin contenido temático no se convierten en términos de búsqueda.
    if uncertain_reply(prompt):
        return previous
    reply = re.sub(r'^(?:me interesan?\s+|me refiero a\s+|se trata de\s+|'
                   r'i mean\s+|i am interested in\s+|refiro me a\s+)', '', prompt, flags=re.I)
    fragment = clean_topic(reply, programs, claims)
    if not fragment or re.search(r'(?<!\w)' + re.escape(fragment) + r'(?!\w)', previous):
        combined = previous
    elif re.search(r'(?<!\w)' + re.escape(previous) + r'(?!\w)', fragment):
        combined = fragment
    else:
        combined = previous + '; ' + fragment
    # Solo aceptar el texto extractivo en su mismo orden: un conjunto de
    # palabras idéntico no asegura conservar el alcance de una negación.
    candidate = clean_topic(proposed, programs, claims)
    if len(combined) > 4000:
        raise ValueError('El contexto temático excede el límite; no se recortan restricciones.')
    return candidate if candidate == combined else combined


def repeat_question(question, aspect, state):
    if aspect and aspect in state.aspectos_preguntados:
        position = len(state.aspectos_preguntados) - 1 - state.aspectos_preguntados[::-1].index(aspect)
        if position >= len(state.temas_preguntados) or normalize_text(state.tema) == normalize_text(state.temas_preguntados[position]):
            return True
    words = set(normalize_text(question).split())
    return any(normalize_text(question) == normalize_text(old) or
               len(words & set(normalize_text(old).split())) / max(1, len(words | set(normalize_text(old).split()))) >= 0.75
               for old in state.preguntas_realizadas)


def render_state(topic, programs, claims):
    """Representación compatible con clientes antiguos, sin instrucciones previas."""
    restrictions = [('idioma: ' if c.operador == 'incluir' and isinstance(c.valor, list) and all(len(v) == 2 for v in c.valor) else '') + c.evidencia for c in claims]
    return '\n'.join([topic, *('para ' + p['nombre'] for p in programs), *restrictions])[-4000:]
