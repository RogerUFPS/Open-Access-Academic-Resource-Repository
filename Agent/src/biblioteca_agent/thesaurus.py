"""Etiquetas SKOS para consultas; una relación temática no es una equivalencia."""
from collections import defaultdict
from functools import lru_cache
import json

from .config import RESOURCES_DIR
from .text import query_text


CONCEPT_URL = 'https://vocabularies.unesco.org/thesaurus/'
CONNECTORS = {'de', 'del', 'la', 'las', 'el', 'los', 'en', 'y', 'of', 'the', 'in', 'and'}


def _head(label):
    return next((word for word in label.split() if word not in CONNECTORS), '')


def _safe_label(label, preferred):
    # El tesauro también registra términos de acceso que no son sinónimos
    # estrictos. Limita la expansión automática a variantes de la misma
    # denominación, sin introducir un cambio de núcleo ni de polaridad.
    return (_head(label) == _head(preferred)
            and ('no' in label.split()) == ('no' in preferred.split()))


@lru_cache(maxsize=1)
def _catalog():
    source = (RESOURCES_DIR / 'search/unesco-thesaurus.json').read_text(encoding='utf-8')
    concepts = json.loads(source)['concepts']
    candidates = defaultdict(set)
    for concept_id, row in concepts.items():
        for language, names in row['labels'].items():
            for name in names:
                label = query_text(name)
                if len(label) > 3:
                    candidates[language, label].add(concept_id)
    # Une las etiquetas de un mismo concepto. Una etiqueta compartida por
    # varios conceptos no es evidencia suficiente para elegir entre ellos.
    unique = {key: next(iter(ids)) for key, ids in candidates.items() if len(ids) == 1}
    return concepts, unique


def concept_identifier(term, language):
    return _catalog()[1].get((language, term))


def labels_and_relations(term, language, *, allow_english=False, preserve_labels=False):
    concepts, index = _catalog()
    concept_id = index.get((language, term))
    if not concept_id:
        return (), ()
    concept = concepts[concept_id]
    source = CONCEPT_URL + concept_id
    preferred = query_text(concept['labels'][language][0])
    if term != preferred and not _safe_label(term, preferred):
        return (), ()
    languages = (language, 'en') if allow_english and language == 'es' else (language,)
    equivalents = []
    for lang in languages:
        names = concept['labels'].get(lang, ())
        if not names:
            continue
        preferred_in_language = query_text(names[0])
        for name in names:
            label = query_text(name)
            if (label != term and index.get((lang, label)) == concept_id
                    and (label == preferred_in_language if lang != language
                         else _safe_label(label, preferred_in_language))):
                equivalents.append((name if preserve_labels else label, source))
    related = []
    for target in concept['related']:
        labels = concepts.get(target, {}).get('labels', {}).get(language, ())
        if labels:
            related.append((labels[0], CONCEPT_URL + target))
    return tuple(dict.fromkeys(equivalents)), tuple(related)
