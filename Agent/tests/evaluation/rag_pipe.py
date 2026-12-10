"""Private in-process protocol; only the dedicated Docker pipe carries its bytes."""
import hashlib
import json


SAMPLE = ('CASE-001', 'CASE-002', 'CASE-004', 'CASE-024', 'CASE-026')
LIMIT = 1_000_000


def pack(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique_json(raw):
    def pairs(items):
        result = dict(items)
        if len(result) != len(items):
            raise ValueError('Claves repetidas.')
        return result
    return json.loads(raw, object_pairs_hook=pairs)


def encode_transfer(cases, dataset, catalog, metadata, aggregate):
    if tuple(cases) != SAMPLE or any(not isinstance(examples, list) or len(examples) > 3 for examples in cases.values()):
        raise ValueError('Selección incompatible.')
    payload = dict(schema_version=2, dataset_sha256=dataset, catalog_sha256=catalog,
                   metadata_sha256=metadata, aggregate_sha256=aggregate, cases=cases,
                   selection={key: 'selected' if examples else 'empty_success' for key, examples in cases.items()})
    data = pack(payload)
    packet = data + b'\n' + sha(data).encode() + b'\n'
    if len(packet) > LIMIT:
        raise ValueError('Transferencia excede el límite.')
    return packet


def decode_transfer(packet, selection, dataset, catalog, metadata, aggregate):
    if len(packet) > LIMIT or not packet.endswith(b'\n') or packet.count(b'\n') != 2:
        raise ValueError('Transferencia incompleta.')
    raw, checksum, _ = packet.split(b'\n')
    if checksum != sha(raw).encode():
        raise ValueError('Integridad de transferencia incorrecta.')
    data = unique_json(raw)
    if (set(data) != {'schema_version', 'dataset_sha256', 'catalog_sha256', 'metadata_sha256',
                      'aggregate_sha256', 'cases', 'selection'}
            or (data['schema_version'], data['dataset_sha256'], data['catalog_sha256'],
                data['metadata_sha256'], data['aggregate_sha256']) != (2, dataset, catalog, metadata, aggregate)
            or tuple(selection) != SAMPLE or set(data['cases']) != set(SAMPLE)
            or set(data['selection']) != set(SAMPLE)):
        raise ValueError('Transferencia no está ligada a los insumos.')
    for key, examples in data['cases'].items():
        if (not isinstance(examples, list) or len(examples) > 3
                or data['selection'][key] != ('selected' if examples else 'empty_success')
                or any(not isinstance(example, dict) or example.get('stage') != 'clarification' for example in examples)):
            raise ValueError('Selección o etapa incompatible.')
    return data['cases'], data['selection']
