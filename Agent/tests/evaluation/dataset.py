"""Read the canonical, versioned evaluation collection without rewriting it."""
import json
import re


IDS = tuple(f'CASE-{number:03d}' for number in range(1, 31))


def read_versioned(path, *, raw=None):
    text = (path.read_bytes() if raw is None else raw).decode('utf-8').replace('\r\n', '\n')
    if path.suffix.lower() == '.md':
        blocks = re.findall(r'^```json[ \t]*\n(.*?)^```[ \t]*$', text, re.M | re.S)
        if len(blocks) != 1:
            raise ValueError('Se requiere un único bloque JSON del dataset.')
        text = blocks[0]
    data = json.loads(text)
    if not isinstance(data, dict) or (data.get('dataset_id'), data.get('version')) != ('agent-search-quality-es', '1.0.0'):
        raise ValueError('Dataset o versión no soportados.')
    defaults, cases = data.get('defaults'), data.get('cases')
    if (not isinstance(defaults, dict) or not isinstance(cases, list)
            or data.get('case_count') != len(IDS) or len(cases) != len(IDS)
            or any(not isinstance(case, dict) for case in cases)
            or tuple(case.get('case_id') for case in cases) != IDS):
        raise ValueError('El dataset debe contener los 30 IDs canónicos en orden.')
    merged = []
    for raw_case in cases:
        case = {**defaults, **raw_case}
        if (case.get('conversation_mode') != 'independent' or case.get('load_into_rag') is not False
                or any(not isinstance(raw_case.get(key), str) or not raw_case[key].strip()
                       for key in ('user_prompt', 'category', 'expected_query'))
                or any(not isinstance(raw_case.get(key), list)
                       or not all(isinstance(value, str) for value in raw_case[key])
                       for key in ('required_concepts', 'reference_caveats'))):
            raise ValueError('Metadatos o campos del caso incompatibles.')
        merged.append(case)
    return data, merged
