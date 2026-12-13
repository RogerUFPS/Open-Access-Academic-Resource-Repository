"""Interpretación sin catálogo y correspondencia editorial local, trazable y conservadora."""
import hashlib
import json
import re
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .config import RESOURCES_DIR
from .text import area_label, normalize_text, query_text, thematic_tokens
from .academic import source_facets


class ResearchAspect(BaseModel):
    model_config = ConfigDict(extra='forbid')
    texto: str = Field(min_length=1, max_length=220)
    rol: Literal['objeto', 'proposito', 'metodo', 'herramienta', 'poblacion', 'contexto']
    dominio: str = Field(min_length=1, max_length=100)


class ResearchReading(BaseModel):
    model_config = ConfigDict(extra='forbid')
    aspectos: list[ResearchAspect] = Field(min_length=1, max_length=8)


_STOPWORDS = frozenset({'de', 'del', 'la', 'el', 'los', 'las', 'y', 'e', 'en',
                        'para', 'por', 'con', 'a', 'como', 'un', 'una'})


def _broken_span(phrase):
    words = phrase.split()
    return bool(words) and (words[0] in _STOPWORDS or words[-1] in _STOPWORDS)


def source_spans(topic):
    """Opciones literales acotadas: conserva el tema y evita fragmentos rotos."""
    normalized = query_text(topic)
    words = normalized.split()
    result = list(dict.fromkeys(source_facets(topic)))
    if normalized and len(normalized) <= 220 and normalized not in result:
        result.insert(0, normalized)
    for size in range(1, 7):
        for start in range(len(words) - size + 1):
            phrase = ' '.join(words[start:start + size])
            if (len(phrase) <= 220 and phrase not in result
                    and not _broken_span(phrase)):
                result.append(phrase)
            if len(result) >= 128:
                return result
    return result


@lru_cache(maxsize=1)
def policy():
    raw = (RESOURCES_DIR / 'catalog/disciplinary_policy.json').read_bytes()
    data = json.loads(raw)
    for key, field in [('dominios', 'nombre'), ('programas', 'programa')]:
        names = [normalize_text(r[field]) for r in data[key]]
        if len(names) != len(set(names)):
            raise ValueError('Política disciplinar ambigua')
    domains = {d['nombre'] for d in data['dominios']}
    if any(set(p['dominios']) - domains for p in data['programas']):
        raise ValueError('Dominio desconocido en política')
    for profile in data['programas']:
        for domain, anchors in profile.get('anclas_por_dominio', {}).items():
            if domain not in profile['dominios'] or not anchors or not all(normalize_text(a) for a in anchors):
                raise ValueError('Evidencia de especialidad inválida')
    if any(c['dominio'] not in domains or c['rol'] not in ('objeto', 'proposito')
           for d in data['dominios'] for c in d.get('componentes', [])):
        raise ValueError('Composición disciplinar inválida')
    data['digest'] = hashlib.sha256(raw).hexdigest()
    return data


EDUCATION_DOMAINS = frozenset({
    'métodos de enseñanza y estudio',
    'estudio y enseñanza de las matemáticas',
    'enseñanza y educación en ciencias naturales',
    'medios educativos (tecnología educativa)',
    'formación de docentes',
    'tecnología digital educativa',
})

_EDUCATION_EVIDENCE = re.compile(
    r'\b(?:ensenanza|ensenar|didactic\w*|docencia|docente\w*|pedagog\w*|educacion|'
    r'educativ\w*|aprendizaje|curricul\w*|profesorado)\b')

# Expresiones técnicas de IA/ML: no expresan una intención educativa por sí mismas.
_TECHNICAL_LEARNING = re.compile(
    r'\b(?:'
    r'aprendizaje\s+(?:automatico|profundo|supervisado|no\s+supervisado|'
    r'semi\s*supervisado|auto\s*supervisado|autosupervisado|por\s+refuerzo|'
    r'de\s+refuerzo|federado|multimodal|continuo|por\s+imitacion|de\s+maquina|'
    r'de\s+representaciones)|'
    r'transferencia\s+de\s+aprendizaje|'
    r'machine\s+learning|deep\s+learning|reinforcement\s+learning|'
    r'redes?\s+neuronales?|modelos?\s+de\s+lenguaje|llm|'
    r'inteligencia\s+artificial|ia|vision\s+por\s+computador\w*|'
    r'procesamiento\s+de\s+lenguaje\s+natural'
    r')\b')


def education_evidence(topic):
    """Un dominio educativo exige respaldo léxico explícito en el tema."""
    normalized = normalize_text(topic)
    normalized = _TECHNICAL_LEARNING.sub(' ', normalized)
    return bool(_EDUCATION_EVIDENCE.search(normalized))


def resolve_reading(reading, topic, areas, programs):
    """El modelo no selecciona programas. Cada selección requiere una regla y relación reales."""
    rules = policy()
    domains = {d['nombre']: d for d in rules['dominios']}
    profiles = {normalize_text(p['programa']): p for p in rules['programas']}
    facets, accepted, selected = [], set(), set()
    normalized = normalize_text(topic)
    education_supported = education_evidence(topic)
    covered, expanded = set(), []
    for aspect in reading.aspectos:
        if aspect.dominio not in domains:
            raise ValueError('Dominio desconocido en interpretación')
        if (' ' + normalize_text(aspect.texto) + ' ') not in (' ' + normalized + ' '):
            raise ValueError('Interpretación sin evidencia literal')
        covered.update(thematic_tokens(aspect.texto))
        # Una población o un contexto no acreditan por sí solos una carrera.
        if aspect.rol in ('poblacion', 'contexto', 'herramienta'):
            continue
        components = domains[aspect.dominio].get('componentes', [])
        # Composición de un solo nivel, no recursión ni asociación por palabras.
        expanded.extend((ResearchAspect(texto=aspect.texto, **part), aspect.dominio)
                        for part in components)
        if not components:
            expanded.append((aspect, None))
    for aspect, origin in expanded:
        if (aspect.dominio in EDUCATION_DOMAINS and aspect.rol in ('objeto', 'proposito', 'metodo')
                and not education_supported):
            continue
        domain = domains[aspect.dominio]
        labels = {normalize_text(n) for n in domain['areas']}
        ids = {a['id'] for a in areas if normalize_text(area_label(a['nombre'])) in labels}
        supported = {}
        span = ' ' + normalize_text(aspect.texto) + ' '
        for program in programs:
            profile = profiles.get(normalize_text(program['nombre']))
            overlap = ids.intersection(program.get('areas', []))
            if profile and aspect.dominio in profile['dominios'] and overlap:
                anchors = profile.get('anclas_por_dominio', {}).get(aspect.dominio, ())
                if not anchors or any(f' {normalize_text(anchor)} ' in span for anchor in anchors):
                    supported[str(program['id'])] = sorted(overlap)
        ids = {a for values in supported.values() for a in values}
        accepted.update(ids)
        selected.update(int(p) for p in supported)
        facets.append({'texto': aspect.texto, 'rol': aspect.rol, 'dominio': aspect.dominio,
                       'areas': sorted(ids), 'programas': [int(p) for p in supported],
                       'areas_por_programa': supported,
                       'relacion': 'directa' if supported else 'sin_correspondencia',
                       'razon': 'Regla editorial de dominio y relación vigente del catálogo.',
                       'derivada_de': origin,
                       'politica': rules['digest']})
    if not thematic_tokens(topic) <= covered:
        facets.append({'texto': topic, 'areas': [], 'programas': [],
                       'relacion': 'sin_correspondencia', 'razon': 'La interpretación omitió parte del tema.'})
    educational = bool(re.search(r'\b(?:ensenanza|ensenar|didactica|teaching|ensino|ensinar)\b', normalized))
    teaching = EDUCATION_DOMAINS
    has_purpose = any(a.dominio in teaching and a.rol == 'proposito' for a, _ in expanded)
    has_subject = any(a.rol == 'objeto' and a.dominio not in teaching | {'otra disciplina'} for a, _ in expanded)
    question = ''
    if educational and not (has_purpose and has_subject):
        question = ('Para relacionar la materia con su enseñanza, indique qué contenido desea enseñar '
                    'y qué estrategia o dificultad de aprendizaje quiere investigar. Indique también el nivel educativo.')
    elif not any(a.rol == 'objeto' for a, _ in expanded):
        question = '¿Qué fenómeno o contenido desea estudiar y con qué propósito? La población o el contexto por sí solos no definen el objeto de la búsqueda.'
    return accepted, selected, facets, question
