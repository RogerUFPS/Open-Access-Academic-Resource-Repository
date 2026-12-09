import modal


APP_NAME = "biblioteca-qwen-modal-tests"
MODEL_NAME = "Qwen/Qwen3-4B-Instruct-2507"
SERVED_MODEL_NAME = "biblioteca-qwen3-4b-instruct-2507"
VLLM_PORT = 8000

vllm_image = (
    modal.Image.from_registry(
        "nvidia/cuda:12.9.0-devel-ubuntu22.04",
        add_python="3.12",
    )
    .entrypoint([])
    .uv_pip_install(
        "vllm==0.21.0",
        "transformers==5.8.1",
    )
)

hf_cache = modal.Volume.from_name(
    "biblioteca-huggingface-cache",
    create_if_missing=True,
)
vllm_cache = modal.Volume.from_name(
    "biblioteca-vllm-cache",
    create_if_missing=True,
)

app = modal.App(APP_NAME)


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
            "81920",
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


@app.local_entrypoint()
async def smoke():
    import asyncio
    import json
    import urllib.request
    import urllib.error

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
