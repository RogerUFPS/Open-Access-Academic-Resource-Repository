"""Métricas observables, no evaluadas por otro LLM."""
import unicodedata


def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFKD', text.casefold()) if not unicodedata.combining(c))


def score(case, response, analysis):
    failures = []
    names = [normalized(p['nombre']) for p in response['programas_seleccionados']]
    if response['estado'] not in case['estados']:
        failures.append('estado_no_esperado')
    if case.get('sin_programas') and names:
        failures.append('programas_no_justificados')
    for fragment in case.get('mensaje_requerido', []):
        if normalized(fragment) not in normalized(response.get('mensaje') or ''):
            failures.append('aclaracion_incompleta:' + fragment)
    for alternatives in case.get('requeridos', []):
        if not any(normalized(label) in name for label in alternatives for name in names):
            failures.append('faceta_sin_programa:' + '|'.join(alternatives))
    forbidden = [name for name in names if any(normalized(label) in name for label in case.get('prohibidos', []))]
    if forbidden:
        failures.append('programas_improcedentes:' + '|'.join(forbidden))
    allowed = case.get('permitidos')
    extra = [name for name in names if not any(normalized(label) in name for label in allowed)] if allowed is not None else []
    if extra:
        failures.append('programas_fuera_referencia:' + '|'.join(extra))
    chains = [normalized(s['cadena']) for s in response.get('busquedas', [])]
    for concept in case.get('conceptos_requeridos', []):
        if not chains or any(normalized(concept) not in chain for chain in chains):
            failures.append('concepto_perdido:' + concept)
    for concept in case.get('conceptos_prohibidos', []):
        if any(normalized(concept) in chain for chain in chains):
            failures.append('concepto_improcedente:' + concept)
    for label in case.get('filtros_no_aplicados_requeridos', []):
        if not any(normalized(label) in normalized(f['filtro']) for f in response.get('filtros_no_aplicados', [])):
            failures.append('restriccion_omitida:' + label)
    if case.get('sin_filtros_catalogo') and analysis.get('filtros_catalogo'):
        failures.append('filtros_heredados')
    # Ids de filtros dependen del catálogo; comprobar idioma por valor, no id fijo.
    for expected in case.get('filtros_esperados', {}).values():
        if not any(v == expected for v in analysis.get('filtros_catalogo', {}).values()):
            failures.append('filtro_no_conservado:' + str(expected))
    return {'cumple_referencia': not failures, 'fallos': failures,
        'programas_improcedentes': len(set(forbidden + extra + (names if case.get('sin_programas') else []))),
        'falso_positivo_fuera_cobertura': case['tipo'] == 'sin_cobertura' and bool(names),
        'rechazo_innecesario': case['tipo'] == 'pertinente' and response['estado'] == 'informacion_insuficiente'}
