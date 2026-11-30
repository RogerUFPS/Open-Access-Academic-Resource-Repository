"""Contrato compacto de pertinencia; validación local independiente del proveedor."""
from pydantic import BaseModel, ConfigDict, Field
from .academic import named_catalog
from .text import normalize_text, thematic_tokens


class TopicFacet(BaseModel):
    model_config = ConfigDict(extra='forbid')
    texto: str = Field(min_length=1, max_length=220)
    areas: list[str] = Field(max_length=3)


class DirectVerdict(BaseModel):
    model_config = ConfigDict(extra='forbid')
    facetas: list[TopicFacet] = Field(min_length=1, max_length=4)
    programas: list[str] = Field(max_length=6)


def decode_verdict(verdict, topic, areas, programs):
    names, catalog = named_catalog(areas)
    general = {a['nombre'] for a in catalog if a.get('general')}
    by_name = {p['nombre']: p for p in programs}
    if len(by_name) != len(programs) or set(verdict.programas) - by_name.keys():
        raise ValueError('Programa desconocido o ambiguo')
    facets = []
    for f in verdict.facetas:
        if set(f.areas) - names.keys() or f' {normalize_text(f.texto)} ' not in f' {normalize_text(topic)} ':
            raise ValueError('Faceta o área ajena a la consulta')
        # Una familia general no acredita disciplinas específicas.
        accepted = sorted({names[n] for n in f.areas if n not in general})
        facets.append({'texto': f.texto, 'areas': accepted,
                       'relacion': 'directa' if accepted else 'sin_correspondencia',
                       'razon': 'Correspondencia disciplinar propuesta; validada contra el catálogo.'})
    # Una faceta general no puede añadir disciplinas ausentes en todas sus
    # partes cuando estas cubren íntegramente el mismo objeto. Resolver desde
    # las más específicas evita que el orden del modelo determine el resultado.
    for parent in sorted(facets, key=lambda f: len(f['texto'])):
        phrase = normalize_text(parent['texto'])
        children = [f for f in facets if len(normalize_text(f['texto'])) < len(phrase)
                    and (" " + normalize_text(f["texto"]) + " ") in f" {phrase} "]
        if len(children) < 2:
            continue
        child_tokens = set().union(*(thematic_tokens(f['texto']) for f in children))
        if thematic_tokens(parent['texto']) <= child_tokens:
            corroborated = {a for f in children for a in f['areas']}
            parent['areas'] = sorted(set(parent['areas']) & corroborated)
            if not parent['areas']:
                parent['relacion'] = 'sin_correspondencia'
    covered = set().union(*(thematic_tokens(f['texto']) for f in facets))
    if not thematic_tokens(topic) <= covered:
        facets.append({'texto': topic, 'areas': [], 'relacion': 'sin_correspondencia',
                       'razon': 'La verificación omitió parte del tema.'})
    accepted = {a for f in facets for a in f['areas']}
    selected = {by_name[n]['id'] for n in verdict.programas if accepted.intersection(by_name[n].get('areas', []))}
    return accepted, selected, facets


def uncovered_facets(facets, selected_areas, selected_programs=None):
    """Cubrir una de varias disciplinas de una faceta no acredita las demás."""
    return [f for f in facets if f['relacion'] != 'directa' or not f['areas']
            or (not set(f['programas']).intersection(selected_programs or []) if 'programas' in f
                else not set(f['areas']) <= set(selected_areas))]
