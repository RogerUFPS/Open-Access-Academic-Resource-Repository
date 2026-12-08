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
            "--uvicorn-log-level",
            "info",
        ]
        self.process = subprocess.Popen(command)

    @modal.exit()
    def stop(self):
        self.process.terminate()


@app.local_entrypoint()
async def smoke():
    import asyncio
    import os
    import urllib.request
    import tomllib

    url = await QwenServer.get_url.aio()
    config_path = os.path.expanduser("~/.modal.toml")
    with open(config_path, "rb") as handle:
        modal_config = tomllib.load(handle)
    profile = next(
        (name for name, values in modal_config.items()
         if isinstance(values, dict) and values.get("active")),
        None,
    )
    if profile is None:
        raise RuntimeError("No hay un perfil Modal activo.")
    credentials = modal_config[profile]
    deadline = asyncio.get_running_loop().time() + 1200
    while asyncio.get_running_loop().time() < deadline:
        try:
            request = urllib.request.Request(
                f"{url}/health",
                headers={
                    "Modal-Key": credentials["token_id"],
                    "Modal-Secret": credentials["token_secret"],
                },
            )
            await asyncio.to_thread(
                urllib.request.urlopen,
                request,
                timeout=10,
            )
            print(f"Modal Qwen server ready: {url}")
            return
        except Exception:
            await asyncio.sleep(5)
    raise TimeoutError("Modal Qwen server did not become ready within 10 minutes")
