"""Backend-side sandbox entry point; not an endpoint or a production import."""
import argparse
import contextlib
import ipaddress
import json
import logging
import os
from pathlib import Path
import re
import resource
import stat
import sys
from unittest.mock import patch

from dataset import read_versioned
from rag_pipe import SAMPLE, encode_transfer, sha, unique_json


# Exact aggregate recipe fixed in baseline-inputs/rag-readonly-01/preparation-report.md.
AGGREGATE = """
WITH active AS (
 SELECT r.id,r.example_id,r.number,r.stage,r.scope,r.language,r.content_hash
 FROM public.agent_ragrevision r JOIN public.agent_ragexample e ON e.active_revision_id=r.id AND e.id=r.example_id
 WHERE e.status='approved' AND r.review_status='approved' AND r.stage='clarification'
), metadata AS (
 SELECT a.id,jsonb_build_array(a.id,a.example_id,a.number,a.stage,a.scope,a.language,a.content_hash,
   COALESCE((SELECT jsonb_agg(jsonb_build_array(d.kind,d.object_id,d.source_hash) ORDER BY d.id)
             FROM public.agent_ragdependency d WHERE d.revision_id=a.id),'[]'::jsonb),
   COALESCE((SELECT jsonb_agg(jsonb_build_array(b.id,b.model_name,b.model_revision,b.input_hash,
             b.input_hash=a.content_hash) ORDER BY b.id)
             FROM public.agent_ragembedding b WHERE b.revision_id=a.id AND b.model_name=%s
                   AND b.model_revision=%s),'[]'::jsonb)) AS row_meta
 FROM active a
)
SELECT encode(sha256(convert_to(jsonb_build_array('rag-approved-clarification-metadata-v1',%s::text,%s::text,
              COALESCE(jsonb_agg(row_meta ORDER BY id),'[]'::jsonb))::text,'UTF8')),'hex') FROM metadata
"""


class Degraded(RuntimeError):
    pass


class WarningTrap:
    @staticmethod
    def warning(*_args, **_kwargs):
        # In this dedicated process only. An observed degradation aborts, even
        # though production deliberately converts it to an empty list.
        raise Degraded()


def select(retrieval, queries):
    if tuple(queries) != SAMPLE:
        raise ValueError('Solo se admite la muestra autorizada.')
    results = {}
    with patch.object(retrieval, 'logger', WarningTrap()):
        for case_id, prompt in queries.items():
            if not isinstance(prompt, str) or not 3 <= len(prompt) <= 4000 or not prompt.strip():
                raise ValueError('Prompt inválido.')
            results[case_id] = retrieval.retrieve_examples(prompt, stage='clarification')
    return results


def compose_ip(value):
    ip = ipaddress.IPv4Address(value)
    if not any(ip in ipaddress.IPv4Network(prefix) for prefix in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')):
        raise ValueError('Se requiere IP privada Docker verificada.')
    return str(ip)


def prepare(queries, verify, retrieval=None):
    # `verify` enters and leaves its own attested read-only transaction.
    with verify():
        result = select(retrieval, queries) if retrieval is not None else None
    # Fresh snapshot catches observable drift outside the retrieval transaction.
    with verify():
        pass
    return result


@contextlib.contextmanager
def mute_process_output():
    """Suppress library text, including writes bypassing Python logging."""
    with open(os.devnull, 'w') as sink:
        saved = [os.dup(fd) for fd in (1, 2)]
        try:
            for fd in (1, 2):
                os.dup2(sink.fileno(), fd)
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                yield
        finally:
            for fd, duplicate in zip((1, 2), saved):
                os.dup2(duplicate, fd)
                os.close(duplicate)


def backend_inputs(args, meta):
    import django
    import httpx
    from django.conf import settings

    db_ip, encoder_ip = compose_ip(args.db), compose_ip(args.encoder)
    if db_ip == encoder_ip or os.environ.get('DJANGO_SETTINGS_MODULE', 'config.settings') != 'config.settings':
        raise ValueError('Identidad local incompatible.')
    os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings'
    # Prevent libpq environment/service fallback before opening a connection.
    for key in list(os.environ):
        if key.startswith('PG'):
            del os.environ[key]
    db = settings.DATABASES['default']
    if (set(settings.DATABASES) != {'default'} or settings.DATABASE_ROUTERS
            or db['ENGINE'] != 'django.db.backends.postgresql' or db['HOST'] != 'postgres'
            or str(db['PORT']) != '5432' or not all(db[key] for key in ('NAME', 'USER', 'PASSWORD'))
            or settings.RAG_ENCODER_URL.rstrip('/') != 'http://agent-embeddings:8000'):
        raise ValueError('Configuración no coincide con Compose verificado.')
    sslmode = db.get('OPTIONS', {}).get('sslmode')
    if sslmode not in ('disable', 'allow', 'prefer', 'require', 'verify-ca', 'verify-full'):
        raise ValueError('TLS de PostgreSQL no verificable.')
    db.update(CONN_MAX_AGE=0, OPTIONS={'sslmode': sslmode, 'hostaddr': db_ip, 'connect_timeout': 3,
        'options': '-c default_transaction_read_only=on -c statement_timeout=8000 -c lock_timeout=2000'})
    for name in ('RAG_ENABLED', 'RAG_QUERY_TIMEOUT_SECONDS', 'RAG_INDEX_TIMEOUT_SECONDS',
                 'RAG_BOOTSTRAP_TIMEOUT_SECONDS', 'RAG_MIN_SIMILARITY', 'RAG_MAX_SIMILARITY_GAP'):
        if getattr(settings, name) != meta['effective_backend_config'][name]:
            raise ValueError('Configuración RAG distinta.')
    if not settings.RAG_ENABLED or not meta['effective_backend_config']['encoder_matches_compose_service']:
        raise ValueError('RAG deshabilitado o E5 no fijado.')
    # Only this process resolves the verified Compose service to a literal.
    settings.DEBUG = False
    settings.RAG_ENCODER_URL = f'http://{encoder_ip}:8000'
    django.setup()
    from django.db import connection, transaction
    from apps.agent import rag_retrieval
    from apps.agent.views import build_public_snapshot

    if meta['model_profile'] != dict(expected_dimensions=384, name=rag_retrieval.MODEL,
                                    recipe=rag_retrieval.RECIPE, revision=rag_retrieval.REVISION):
        raise ValueError('Perfil E5 distinto.')
    def health():
        with httpx.Client(trust_env=False, follow_redirects=False, timeout=3) as client:
            response = client.get(settings.RAG_ENCODER_URL + '/health')
            response.raise_for_status()
            data = response.json()
            if data.get('ready') is not True or data.get('model_id') != rag_retrieval.MODEL_ID:
                raise ValueError('Identidad funcional E5 no confirmada.')

    def check(cursor):
        cursor.execute(AGGREGATE, (rag_retrieval.MODEL, rag_retrieval.MODEL_REVISION) * 2)
        if cursor.fetchone() != (meta['aggregate_sha256'],):
            raise ValueError('Cambió el estado fijado.')
        # Same public serialization used by cached_public_snapshot, no cache/write.
        public = json.dumps(build_public_snapshot(), ensure_ascii=False, sort_keys=True,
                            separators=(',', ':'), default=str).encode()
        if sha(public) != args.catalog_sha256:
            raise ValueError('Cambió el estado fijado.')

    @contextlib.contextmanager
    def verify():
        health()
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
                cursor.execute("SELECT host(inet_server_addr()), inet_server_port(), current_setting('transaction_read_only'),"
                               "current_setting('transaction_isolation'), current_setting('server_version_num')::integer,"
                               "(SELECT extversion FROM pg_extension WHERE extname='vector')")
                if cursor.fetchone() != (db_ip, 5432, 'on', 'repeatable read',
                                         meta['postgres_version_num'], meta['pgvector_version']):
                    raise ValueError('Servidor o transacción no verificados.')
                check(cursor)
                yield
                check(cursor)
            transaction.set_rollback(True)

    return verify, rag_retrieval


def main():
    parser = argparse.ArgumentParser()
    for name in ('db', 'encoder', 'catalog-sha256', 'metadata-sha256', 'dataset-sha256', 'retrieval-sha256'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        if not args.verify_only and not stat.S_ISFIFO(os.fstat(sys.stdout.fileno()).st_mode):
            raise ValueError('Salida solo por pipe privado.')
        raw = sys.stdin.buffer.read(1_100_001)
        if len(raw) > 1_100_000:
            raise ValueError('Insumos demasiado grandes.')
        split = raw.index(b'\n')
        first = raw[:split]
        if not re.fullmatch(rb'[1-9][0-9]{0,6}', first):
            raise ValueError('Marco inválido.')
        stop = split + 1 + int(first)
        doc, metadata = raw[split + 1:stop], raw[stop:]
        meta = unique_json(metadata)
        if (sha(doc) != args.dataset_sha256 or sha(metadata) != args.metadata_sha256 or meta['schema_version'] != 1
                or meta['scope_version'] != 'rag-approved-clarification-metadata-v1'
                or meta['backend_base_commit'] != '72018c350018fbcc8d62b110f631df83419ad826'
                or sha(Path('apps/agent/rag_retrieval.py').read_bytes()) != args.retrieval_sha256
                or any(not re.fullmatch('[a-f0-9]{64}', value) for value in (args.catalog_sha256, meta['aggregate_sha256']))):
            raise ValueError('Insumos no coinciden con sus huellas.')
        _, cases = read_versioned(Path('dataset.md'), raw=doc)
        queries = {case['case_id']: case['user_prompt'] for case in cases if case['case_id'] in SAMPLE}
        with mute_process_output():
            verify, retrieval = backend_inputs(args, meta)
            results = prepare(queries, verify, None if args.verify_only else retrieval)
            packet = (None if results is None else encode_transfer(
                results, args.dataset_sha256, args.catalog_sha256, args.metadata_sha256, meta['aggregate_sha256']))
        if packet is not None:
            sys.stdout.buffer.write(packet)
            sys.stdout.buffer.flush()
        print('RAG local: verificación completada; sin detalles privados.', file=sys.stderr)
    except Exception:
        print('RAG local: BLOCKED (identidad, recuperación o transferencia no comprobada).', file=sys.stderr)
        return 2
    return 0
