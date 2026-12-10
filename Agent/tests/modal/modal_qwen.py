import asyncio
from contextlib import redirect_stdout
import hashlib
import html
import io
import json
import os
from pathlib import Path
import re
import subprocess
import time

import modal


APP_NAME = "biblioteca-qwen-modal-tests"
MODEL_NAME = "Qwen/Qwen3-4B-Instruct-2507"
SERVED_MODEL_NAME = "biblioteca-qwen3-4b-instruct-2507"
VLLM_PORT = 8000
MAX_MODEL_LEN = 16_384
AGENT_ROOT = next(
    (
        parent
        for parent in Path(__file__).resolve().parents
        if parent.name == "Agent"
        and (parent / "src/biblioteca_agent").is_dir()
        and (parent / "tests/evaluation").is_dir()
    ),
    None,
)

vllm_image = (
    modal.Image.from_registry(
        "nvidia/cuda:12.9.0-devel-ubuntu22.04",
        add_python="3.12",
    )
    .entrypoint([])
    .pip_install(
        "vllm==0.21.0",
        "transformers==5.8.1",
        "pydantic==2.12.5",
        "httpx==0.28.1",
        "openai==3.55.1",
        "yake==0.4.8",
    )
)
if AGENT_ROOT is not None:
    for local_path, remote_path in (
        (AGENT_ROOT / "src", "/app/src"),
        (AGENT_ROOT / "scripts", "/app/scripts"),
        (AGENT_ROOT / "resources", "/app/resources"),
        (AGENT_ROOT / "tests/evaluation", "/app/tests/evaluation"),
    ):
        vllm_image = vllm_image.add_local_dir(local_path, remote_path=remote_path)

hf_cache = modal.Volume.from_name(
    "biblioteca-huggingface-cache",
    create_if_missing=True,
)
vllm_cache = modal.Volume.from_name(
    "biblioteca-vllm-cache",
    create_if_missing=True,
)

app = modal.App(APP_NAME)


@app.function(image=vllm_image, timeout=10 * 60)
def preflight_eval_image():
    from importlib.metadata import PackageNotFoundError, version
    import platform
    import sys

    required = ("vllm", "transformers", "pydantic", "httpx", "openai", "yake")
    installed = {}
    for package in required:
        try:
            installed[package] = version(package)
        except PackageNotFoundError as exc:
            raise RuntimeError(f"Modal image is missing {package}.") from exc

    sys.path[:0] = ["/app/tests/evaluation", "/app/src"]
    from canonical_run import run_canonical
    from biblioteca_agent.runtime import AgentRuntime

    return {
        "status": "ready",
        "python": platform.python_version(),
        "packages": installed,
        "agent_import": AgentRuntime.__name__,
        "canonical_runner": run_canonical.__name__,
        "gpu_requested": False,
    }


@app.server(
    image=vllm_image,
    gpu=["L4", "L40S", "A10G"],
    port=VLLM_PORT,
    scaledown_window=15 * 60,
    startup_timeout=20 * 60,
    volumes={
        "/root/.cache/huggingface": hf_cache,
        "/root/.cache/vllm": vllm_cache,
    },
    unauthenticated=False,
)
class QwenServer:
    @modal.enter()
    def start(self):
        import subprocess
        import threading

        command = [
            "vllm",
            "serve",
            MODEL_NAME,
            "--host",
            "0.0.0.0",
            "--port",
            str(VLLM_PORT),
            "--served-model-name",
            SERVED_MODEL_NAME,
            "--enable-auto-tool-choice",
            "--tool-call-parser",
            "hermes",
            "--max-model-len",
            str(MAX_MODEL_LEN),
            "--uvicorn-log-level",
            "info",
        ]
        self.process = subprocess.Popen(command)

        def monitor_process():
            returncode = self.process.wait()
            print(
                f"vLLM subprocess stopped with return code {returncode}",
                flush=True,
            )

        monitor = threading.Thread(target=monitor_process, daemon=True)
        monitor.start()

    @modal.exit()
    def stop(self):
        if self.process.poll() is None:
            self.process.terminate()


@app.function(
    image=vllm_image,
    gpu=["L4", "L40S", "A10G"],
    timeout=4 * 60 * 60,
    startup_timeout=20 * 60,
    volumes={
        "/root/.cache/huggingface": hf_cache,
        "/root/.cache/vllm": vllm_cache,
    },
)
def evaluate_canonical_cases(cases_data: bytes, snapshot_data: bytes, commit_sha: str):
    import contextlib
    import logging
    import sys
    import urllib.error
    import urllib.request
    from pathlib import Path
    from types import SimpleNamespace

    if len(cases_data) > 1_000_000 or len(snapshot_data) > 50_000_000:
        raise ValueError("Modal evaluation inputs exceed their size limits.")
    if not re.fullmatch(r"[a-f0-9]{40}", commit_sha):
        raise ValueError("A full commit SHA is required.")

    os.environ.update({
        "AGENT_MODEL_NAME": "qwen",
        "AGENT_SERVED_MODEL": SERVED_MODEL_NAME,
        "MODEL_CHECKPOINT": MODEL_NAME,
        "AGENT_INFERENCE_BASE_URL": f"http://127.0.0.1:{VLLM_PORT}/v1",
        "AGENT_INFERENCE_API_KEY": "modal-loopback-only",
        "AGENT_INFERENCE_TIMEOUT_SECONDS": "1800",
        "AGENT_CLASSIFICATION_MODE": "stable",
    })
    sys.path[:0] = ["/app/tests/evaluation", "/app/src"]

    cases_path = Path("/tmp/modal-cases.md")
    snapshot_path = Path("/tmp/modal-catalog.json")
    vllm_log_path = Path("/tmp/modal-vllm.log")
    cases_path.write_bytes(cases_data)
    snapshot_path.write_bytes(snapshot_data)
    from biblioteca_agent.catalog import _validate_snapshot
    from canonical_run import run_canonical
    from dataset import read_versioned
    from harness import canonical, digest

    _, selected_cases = read_versioned(cases_path, raw=cases_data)
    if len(selected_cases) != 30:
        raise ValueError("Modal evaluation requires the canonical 30 cases.")
    snapshot = _validate_snapshot(json.loads(snapshot_data))
    if set(snapshot) != {
        "schema_version", "programas", "areas", "filtros", "plataformas", "revistas"
    }:
        raise ValueError("Catalog input is not the canonical Agent snapshot.")
    catalog_hash = digest(canonical(snapshot))

    vllm_log = vllm_log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
        [
            "vllm", "serve", MODEL_NAME, "--host", "127.0.0.1",
            "--port", str(VLLM_PORT), "--served-model-name", SERVED_MODEL_NAME,
            "--enable-auto-tool-choice", "--tool-call-parser", "hermes",
            "--max-model-len", str(MAX_MODEL_LEN), "--uvicorn-log-level", "error",
        ],
        stdout=vllm_log,
        stderr=subprocess.STDOUT,
    )

    def startup_diagnostics():
        vllm_log.flush()
        return vllm_log_path.read_text(encoding="utf-8", errors="replace")[-4000:]

    try:
        deadline = time.monotonic() + 20 * 60
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(
                    f"vLLM exited before readiness ({process.returncode}). "
                    f"Last startup logs: {startup_diagnostics()}"
                )
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{VLLM_PORT}/health", timeout=10
                ):
                    break
            except (urllib.error.URLError, urllib.error.HTTPError):
                time.sleep(5)
        else:
            raise TimeoutError(
                f"Modal vLLM did not become ready within 20 minutes. "
                f"Last startup logs: {startup_diagnostics()}"
            )

        gpu = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            check=True, capture_output=True, text=True, timeout=15,
        ).stdout.strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{1,80}", gpu):
            raise RuntimeError("Modal GPU identity could not be verified.")

        args = SimpleNamespace(
            cases_file=cases_path,
            snapshot_file=snapshot_path,
            catalog_origin="public_snapshot",
            catalog_sha256=catalog_hash,
            technical=None,
            local_qwen=False,
            modal_qwen=True,
            gguf_sha256=None,
            model="qwen",
            ids="all",
            max_cases=30,
            workers=1,
            case_deadline=600,
            rag_metadata=None,
            rag_context_stdin=False,
            rag_local_producer=False,
            review_socket=None,
        )
        output = io.StringIO()
        logging.disable(logging.CRITICAL)
        with contextlib.redirect_stdout(output):
            return_code = asyncio.run(run_canonical(args))

        lines = output.getvalue().splitlines()
        if not lines:
            raise RuntimeError("Canonical Modal runner returned no evidence.")
        manifest = json.loads(lines[0])
        manifest.update(
            commit_sha=commit_sha,
            modal_gpu=gpu,
            modal_runtime="Modal GPU + vLLM",
            max_model_len=MAX_MODEL_LEN,
            return_code=return_code,
        )
        lines[0] = json.dumps(manifest, ensure_ascii=False, allow_nan=False)
        return {"return_code": return_code, "jsonl": "\n".join(lines) + "\n"}
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=30)
        vllm_log.close()


def render_results(cases_path, traces_path, report_path, commit_sha):
    text = cases_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    blocks = re.findall(r"^```json[ \t]*\n(.*?)^```[ \t]*$", text, re.M | re.S)
    if len(blocks) != 1:
        raise ValueError("Dataset must contain exactly one canonical JSON block.")
    dataset = json.loads(blocks[0])
    cases = dataset.get("cases")
    ids = [f"CASE-{number:03d}" for number in range(1, 31)]
    if (
        dataset.get("dataset_id") != "agent-search-quality-es"
        or dataset.get("version") != "1.0.0"
        or dataset.get("case_count") != 30
        or not isinstance(cases, list)
        or [case.get("case_id") for case in cases] != ids
    ):
        raise ValueError("Dataset does not match the canonical 30-case version.")

    rows = [json.loads(line) for line in traces_path.read_text(encoding="utf-8").splitlines()]
    if not rows or rows[0].get("modo") != "modal_qwen":
        raise ValueError("Trace file is missing the Modal manifest.")
    manifest = rows[0]
    if manifest.get("ids") != ids:
        raise ValueError("Modal manifest does not declare the canonical 30 cases.")
    traces = {}
    last_index = -1
    for row in rows[1:]:
        case_id = row.get("id")
        if case_id not in ids or case_id in traces:
            raise ValueError("Trace file contains an unknown or duplicate case ID.")
        index = ids.index(case_id)
        if index <= last_index:
            raise ValueError("Trace cases are not in canonical order.")
        traces[case_id] = row
        last_index = index
    completed = sum(
        bool(traces.get(case_id, {}).get("contrato_valido")) for case_id in ids
    )
    lines = [
        "# Modal/Qwen — resultados de los 30 casos",
        "",
        f"**Estado técnico:** `{completed}/30` contratos válidos; código de salida `{manifest.get('return_code', 'ver trazas')}`.",
        f"**Commit:** `{commit_sha}`.",
        f"**Modelo:** `{manifest.get('checkpoint', MODEL_NAME)}` (`{manifest.get('modelo', SERVED_MODEL_NAME)}`).",
        f"**GPU Modal:** `{manifest.get('modal_gpu', 'no registrada')}`; runtime `{manifest.get('modal_runtime', 'Modal GPU + vLLM')}`.",
        f"**Dataset:** `{dataset['dataset_id']}` v{dataset['version']}; SHA-256 `{hashlib.sha256(cases_path.read_bytes()).hexdigest()}`.",
        f"**Catálogo:** `{manifest.get('catalog_sha256', 'no registrado')}`; vinculación parcial, ver `catalog-binding/report.md`.",
        "**Alcance:** prompts independientes; referencias y caveats no se enviaron al modelo ni se cargaron en RAG. La evaluación semántica sigue `NOT_RUN`.",
        "",
    ]
    for case in cases:
        case_id = case["case_id"]
        row = traces.get(case_id, {})
        output = row.get("ranking", {}).get("salida_ordenada", {})
        chain_rows = output.get("cadenas", [])
        state = output.get("estado", row.get("estado_tecnico", "NOT_RUN"))
        lines.extend([
            f"## {case_id}",
            "",
            f"**Estado:** `{state}`; contrato válido: `{row.get('contrato_valido', 'NOT_RUN')}`; latencia: `{row.get('segundos_runtime', 'NOT_RUN')}` s.",
            "",
            f"**Prompt original:** {html.escape(case['user_prompt'])}",
            "",
        ])
        if not chain_rows:
            lines.extend(["**Cadena(s) resultante(s):** No se generó ninguna cadena.", ""])
        else:
            lines.extend(["**Cadena(s) resultante(s):**", ""])
            for chain in chain_rows:
                lines.extend([
                    f"- Plataforma `{chain.get('plataforma_id', 'genérica')}` ({chain.get('caracteres', 0)} caracteres):",
                    "",
                    f"<pre><code>{html.escape(chain.get('cadena', ''))}</code></pre>",
                    "",
                ])
    report_path.write_text("\n".join(lines), encoding="utf-8")


@app.local_entrypoint()
async def main(
    mode: str = "smoke",
    cases_file: str = "",
    snapshot_file: str = "",
    output_file: str = "",
    commit_sha: str = "",
):
    import asyncio
    import json
    import re
    from pathlib import Path
    import urllib.request
    import urllib.error

    if mode == "preflight":
        result = await preflight_eval_image.remote.aio()
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return
    if mode == "evaluate":
        if not (cases_file and snapshot_file and output_file):
            raise ValueError("Evaluation requires dataset, snapshot and output paths.")
        if not re.fullmatch(r"[a-f0-9]{40}", commit_sha):
            raise ValueError("A full commit SHA is required.")
        cases_path = Path(cases_file)
        snapshot_path = Path(snapshot_file)
        output_path = Path(output_file)
        cases_data = cases_path.read_bytes()
        snapshot_data = snapshot_path.read_bytes()
        result = await evaluate_canonical_cases.remote.aio(
            cases_data, snapshot_data, commit_sha
        )
        output_path.write_text(result["jsonl"], encoding="utf-8")
        report_path = output_path.with_name("modal-results.md")
        render_results(cases_path, output_path, report_path, commit_sha)
        print(
            f"Modal evaluation evidence saved: {output_path.name}, "
            f"{report_path.name}; return_code={result['return_code']}"
        )
        if result["return_code"]:
            raise SystemExit(result["return_code"])
        return
    if mode != "smoke":
        raise ValueError("Mode must be 'preflight', 'smoke' or 'evaluate'.")

    url = await QwenServer.get_url.aio()
    import os
    token_id = os.environ.get("MODAL_PROXY_TOKEN_ID")
    token_secret = os.environ.get("MODAL_PROXY_TOKEN_SECRET")
    if not token_id or not token_secret:
        raise RuntimeError("Faltan las variables efímeras del Proxy Token.")
    deadline = asyncio.get_running_loop().time() + 1200
    while asyncio.get_running_loop().time() < deadline:
        try:
            request = urllib.request.Request(
                f"{url}/health",
                headers={
                    "Modal-Key": token_id,
                    "Modal-Secret": token_secret,
                },
            )
            try:
                await asyncio.to_thread(
                    urllib.request.urlopen,
                    request,
                    timeout=10,
                )
            except urllib.request.HTTPError as exc:
                if exc.code in (401, 403, 503):
                    await asyncio.sleep(5)
                    continue
                raise RuntimeError(f"health returned HTTP {exc.code}")
            except urllib.request.URLError as exc:
                raise RuntimeError(f"health network error: {type(exc.reason).__name__}")

            payload = json.dumps(
                {
                    "model": SERVED_MODEL_NAME,
                    "messages": [
                        {
                            "role": "user",
                            "content": "Responder con una sola palabra.",
                        }
                    ],
                    "tools": [
                        {
                            "type": "function",
                            "function": {
                                "name": "smoke_check",
                                "description": "Valida compatibilidad estructurada de herramientas.",
                                "parameters": {
                                    "type": "object",
                                    "properties": {
                                        "ok": {"type": "boolean"}
                                    },
                                    "required": ["ok"],
                                },
                            },
                        }
                    ],
                    "tool_choice": "auto",
                    "max_tokens": 32,
                },
                ensure_ascii=False,
            ).encode("utf-8")
            chat_request = urllib.request.Request(
                f"{url}/v1/chat/completions",
                data=payload,
                headers={
                    "Modal-Key": token_id,
                    "Modal-Secret": token_secret,
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            try:
                with await asyncio.to_thread(
                    urllib.request.urlopen,
                    chat_request,
                    timeout=60,
                ) as response:
                    status = response.status
                    if status != 200:
                        raise RuntimeError(f"chat returned HTTP {status}")
                    chat = json.loads(response.read().decode("utf-8"))
            except urllib.request.HTTPError as exc:
                raise RuntimeError(f"chat returned HTTP {exc.code}")
            except urllib.request.URLError as exc:
                raise RuntimeError(f"chat network error: {type(exc.reason).__name__}")

            choices = chat.get("choices")
            if not isinstance(choices, list) or not choices:
                raise RuntimeError("chat response missing choices")
            message = choices[0].get("message")
            if not isinstance(message, dict):
                raise RuntimeError("chat response missing message")

            print("Modal Qwen health: OK")
            print("Modal Qwen chat/tool-call schema: OK")
            return
        except RuntimeError as exc:
            print(f"Modal smoke diagnostic: {type(exc).__name__}: {exc}", flush=True)
            await asyncio.sleep(5)
    raise TimeoutError("Modal Qwen server did not become ready within 20 minutes")
