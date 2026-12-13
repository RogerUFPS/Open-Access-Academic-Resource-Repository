"""Offline proof of producer protocol, consumer and in-memory review."""
import argparse
from contextlib import nullcontext, redirect_stdout
from dataclasses import replace
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from biblioteca_agent.model import model
from biblioteca_agent.request_context import analysis
from canonical_run import LocalQwenRuntime, run_canonical
from dataset import read_versioned
from local_chain_review import receive, render, safe_chain, socket_path
from rag_local_producer import prepare
from rag_pipe import SAMPLE, decode_transfer, encode_transfer, pack, sha
from test_harness import CATALOG, DATASET


EXAMPLE = dict(id='RAG_PRIVATE_ID', revision_id=424242, stage='clarification', scope='general', language='es',
               prompt='paneles fotovoltaicos', context={'private_marker': 'PRIVATE_SENTINEL'},
               respuesta={}, notas='ONLY_PRIVATE_GUIDANCE', similarity=.93)
PROMPT = 'energía solar y paneles fotovoltaicos'
SAFE = '(energía solar)'
COPY = '(paneles fotovoltaicos)'


class LocalReviewTests(unittest.IsolatedAsyncioTestCase):
    def test_filter_discards_private_copies_unknown_terms_and_injection(self):
        self.assertTrue(safe_chain(SAFE, PROMPT, [EXAMPLE]))
        self.assertTrue(safe_chain('energia solar', PROMPT, [EXAMPLE]))
        for chain in (COPY, 'energía OR solar SECRET_TOKEN', 'energía\033[2J', 'energía\nsolar',
                      'energía@example.invalid', 'energía https://example.invalid', 'enérgia'):
            self.assertFalse(safe_chain(chain, PROMPT, [EXAMPLE]))
        # Masking a copied phrase with Boolean operators does not bypass the gate.
        self.assertFalse(safe_chain('paneles OR fotovoltaicos', PROMPT, [EXAMPLE]))
        self.assertFalse(safe_chain('424242', 'Tema 424242', [EXAMPLE]))
        tty = io.StringIO()
        with self.assertRaises(ValueError):
            render(tty, {'case_id': 'CASE-001', 'chains': [
                {'platform_id': 3, 'chain': SAFE}, {'platform_id': 5, 'chain': 'escape\x1b[2J'}], 'discarded': 0})
        self.assertEqual(tty.getvalue(), '')

    def test_transfer_rejects_truncation_tampering_mismatch_bad_status(self):
        keys = ['a' * 64, 'b' * 64, 'c' * 64, 'd' * 64]
        cases = {case: [EXAMPLE] if pos == 0 else [] for pos, case in enumerate(SAMPLE)}
        packet = encode_transfer(cases, *keys)
        output, status = decode_transfer(packet, SAMPLE, *keys)
        self.assertEqual(output, cases)
        self.assertEqual(list(status.values()), ['selected', *(['empty_success'] * 4)])
        data = json.loads(packet.split(b'\n')[0])
        data['selection']['CASE-001'] = 'empty_success'
        raw = pack(data)
        for corrupt in (b'', packet[:-1], packet + b'\n', packet.replace(b'PRIVATE', b'X', 1),
                        raw + b'\n' + sha(raw).encode() + b'\n'):
            with self.assertRaises(ValueError):
                decode_transfer(corrupt, SAMPLE, *keys)
        with self.assertRaises(ValueError):
            decode_transfer(packet, SAMPLE, keys[0], keys[1], keys[2], 'e' * 64)

    def test_producer_entrypoint_fifo_and_quarantines_text_even_on_degradation(self):
        script = """
import os, sys
from contextlib import nullcontext
from types import SimpleNamespace
import rag_local_producer as producer

calls = 0
def retrieve(query, *, stage):
    global calls
    calls += 1
    print('PRIVATE_MARKER_PYTHON')
    os.write(2, b'PRIVATE_MARKER_NATIVE')
    if calls == 2 and os.environ.get('FAIL_FIXTURE'):
        source.logger.warning('PRIVATE_MARKER_WARNING')
    return [{'stage': stage, 'prompt':'PRIVATE_MARKER_PAYLOAD'}] if calls == 1 else []

source = SimpleNamespace(logger=None, retrieve_examples=retrieve)
producer.backend_inputs = lambda *_: (nullcontext, source)
sys.exit(producer.main())
"""
        import os
        dataset, _ = read_versioned(DATASET)
        for case in dataset['cases']:
            case['user_prompt'] = PROMPT
        doc = b'```json\n' + pack(dataset) + b'\n```\n'
        meta = pack({'schema_version': 1, 'aggregate_sha256': 'd'*64,
                     'scope_version': 'rag-approved-clarification-metadata-v1',
                     'backend_base_commit': '72018c350018fbcc8d62b110f631df83419ad826'})
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'apps/agent/rag_retrieval.py'
            source.parent.mkdir(parents=True)
            source.write_bytes(b'fixture')
            args = [sys.executable, '-c', script, '--db', 'invalid', '--encoder', 'invalid',
                    '--catalog-sha256', 'a'*64, '--metadata-sha256', sha(meta),
                    '--dataset-sha256', sha(doc), '--retrieval-sha256', sha(b'fixture')]
            for failure in ('', '1'):
                proc = subprocess.run(args, cwd=directory, capture_output=True, timeout=10,
                    input=str(len(doc)).encode() + b'\n' + doc + meta,
                    env={**os.environ, 'PYTHONPATH': str(Path(__file__).parent), 'FAIL_FIXTURE': failure})
                self.assertNotIn(b'PRIVATE_MARKER', proc.stderr)
                if failure:
                    self.assertEqual(proc.returncode, 2)
                    self.assertEqual(proc.stdout, b'')
                else:
                    self.assertEqual(proc.returncode, 0)
                    cases, statuses = decode_transfer(proc.stdout, SAMPLE, sha(doc), 'a'*64, sha(meta), 'd'*64)
                    self.assertEqual(cases[SAMPLE[0]][0]['prompt'], 'PRIVATE_MARKER_PAYLOAD')
                    self.assertEqual(statuses[SAMPLE[1]], 'empty_success')
                    self.assertNotIn(b'PRIVATE_MARKER_PYTHON', proc.stdout)

    async def test_producer_pipe_consumer_and_reviewer_without_live_services(self):
        dataset, _ = read_versioned(DATASET)
        for case in dataset['cases']:
            case['user_prompt'] = PROMPT  # ephemeral synthetic input; canonical source untouched
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, metadata, path = [root / name for name in ('cases.json', 'rag.json', 'review.sock')]
            source.write_bytes(pack(dataset))
            agg = 'a' * 64
            metadata.write_bytes(pack({'schema_version': 1, 'aggregate_sha256': agg}))
            cat = sha(pack(json.loads(CATALOG.read_bytes())))
            queue = iter([[EXAMPLE], [], [], [], []])
            fake = SimpleNamespace(logger=object(), retrieve_examples=lambda *a, **k: next(queue))
            cases = prepare({case: PROMPT for case in SAMPLE}, nullcontext, fake)
            payload = encode_transfer(cases, sha(source.read_bytes()), cat, sha(metadata.read_bytes()), agg)
            args = argparse.Namespace(technical=None, local_qwen=True, cases_file=source, snapshot_file=CATALOG,
                catalog_origin='synthetic_fixture', catalog_sha256=cat, case_deadline=None, gguf_sha256='b'*64,
                model='qwen', ids='sample', max_cases=8, workers=1, rag_metadata=metadata, rag_context_stdin=True,
                rag_local_producer=True, review_socket=path)
            seen = []

            async def run(_runtime, request):
                seen.append(len(request.rag_examples))
                self.assertEqual(request.prompt, PROMPT)
                analysis.get()['segundos_total'] = 0
                return dict(estado='informacion_insuficiente', mensaje='text_not_for_review',
                            programas_seleccionados=[], filtros_no_aplicados=[], busquedas=[
                    dict(plataforma_id=None, plataforma='genérica', cadena=SAFE, justificacion='text_not_for_review'),
                    dict(plataforma_id=7, plataforma='text_not_for_review', cadena=COPY, justificacion='text_not_for_review'),
                    dict(plataforma_id=8, plataforma='text_not_for_review', cadena='PRIVATE_SENTINEL', justificacion='text_not_for_review')])

            backend = replace(model.definition, base_url='http://127.0.0.1:8123/v1', api_key='fake')
            output, tty = io.StringIO(), io.StringIO()
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
                server.bind(str(path))
                server.settimeout(5)
                server.listen(1)
                def test_input(data):
                    return patch('canonical_run.sys.stdin', SimpleNamespace(isatty=lambda: False, buffer=io.BytesIO(data)))

                with patch.object(model, 'definition', backend), patch.object(LocalQwenRuntime, 'run', run):
                    with test_input(payload[:-7]), redirect_stdout(output):
                        with self.assertRaises(ValueError):
                            await run_canonical(args)
                    self.assertEqual(seen, [])
                    self.assertEqual(output.getvalue(), '')
                    errors = []
                    def review():
                        try:
                            receive(server, tty, 5)
                        except Exception as exc:
                            errors.append(type(exc).__name__)
                    viewer = threading.Thread(target=review, daemon=True)
                    viewer.start()
                    with test_input(payload), redirect_stdout(output):
                        self.assertEqual(await run_canonical(args), 0)
                    viewer.join(5)
                    self.assertFalse(viewer.is_alive())
                    self.assertEqual(errors, [])
            self.assertEqual(seen, [1, 0, 0, 0, 0])
            manifest, *traces = map(json.loads, output.getvalue().splitlines())
            self.assertEqual(manifest['rag']['seleccion_por_caso']['CASE-001'], 'selected')
            self.assertFalse(manifest['rag']['replay'])
            self.assertEqual(traces[0]['revision_local_cadenas']['descartadas'], 2)
            self.assertIn(SAFE, tty.getvalue())
            self.assertNotIn(COPY, tty.getvalue().split('CASE-002')[0])
            for private in ('PRIVATE_SENTINEL', EXAMPLE['id'], str(EXAMPLE['revision_id']), 'text_not_for_review'):
                self.assertNotIn(private, output.getvalue() + tty.getvalue())
            self.assertNotIn(SAFE, output.getvalue())

    def test_non_tty_and_non_private_path_refuse_review(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            path = parent / 'no-review.sock'
            cmd = [sys.executable, str(Path(__file__).with_name('local_chain_review.py')), '--socket', str(path)]
            result = subprocess.run(cmd, input='', capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(path.exists())
            self.assertEqual(result.stdout, '')
            parent.chmod(0o755)
            with self.assertRaises(ValueError):
                socket_path(path)
