#!/usr/bin/env python3
"""Convierte una descarga RDF/XML de UNESCO a los datos léxicos usados por el agente."""
import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET


SOURCE = 'https://vocabularies.unesco.org/exports/thesaurus/latest/unesco-thesaurus.rdf'
LICENSE = 'https://creativecommons.org/licenses/by-sa/3.0/igo/'
SKOS = 'http://www.w3.org/2004/02/skos/core#'
RDF = 'http://www.w3.org/1999/02/22-rdf-syntax-ns#'
LANG = '{http://www.w3.org/XML/1998/namespace}lang'
PREFIX = 'http://vocabularies.unesco.org/thesaurus/'


def convert(raw):
    concepts = {}
    for row in ET.fromstring(raw):
        uri = row.get(f'{{{RDF}}}about', '')
        if not uri.startswith(PREFIX + 'concept'):
            continue
        labels = {}
        for kind in ('prefLabel', 'altLabel'):
            for item in row.findall(f'{{{SKOS}}}{kind}'):
                language = item.get(LANG)
                if language in ('en', 'es') and item.text and item.text.strip():
                    labels.setdefault(language, []).append(item.text.strip())
        related = sorted({
            item.get(f'{{{RDF}}}resource', '').removeprefix(PREFIX)
            for item in row.findall(f'{{{SKOS}}}related')
            if item.get(f'{{{RDF}}}resource', '').startswith(PREFIX + 'concept')
        })
        if labels:
            concepts[uri.removeprefix(PREFIX)] = {'labels': labels, 'related': related}
    if len(concepts) < 4000:
        raise ValueError('La descarga no contiene el tesauro multidisciplinario esperado.')
    return {'source': SOURCE, 'publisher': 'UNESCO', 'license': LICENSE,
            'sha256': hashlib.sha256(raw).hexdigest(), 'concepts': concepts}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rdf', type=Path)
    args = parser.parse_args()
    print(json.dumps(convert(args.rdf.read_bytes()), ensure_ascii=False, sort_keys=True, separators=(',', ':')))
