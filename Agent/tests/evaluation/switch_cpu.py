"""Ejecuta la prueba real y mide los procesos de llama.cpp desde el host."""
import argparse
import json
from pathlib import Path
import subprocess
import time
from urllib.request import urlopen

from compose_runtime import compose_command, container_id, inference_network

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "data/validacion-cambio-modelo")
    parser.add_argument("--snapshot", type=Path, required=True, help="Snapshot público actual para validar los modelos.")
    parser.add_argument("--url", default="http://127.0.0.1:8001")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if (output / "resultado.json").exists():
        raise SystemExit("Seleccione otro directorio para conservar la evidencia.")
    deadline = time.monotonic() + 7200
    while True:
        try:
            with urlopen(args.url.rstrip("/") + "/ready", timeout=5) as response:
                if response.status == 200:
                    break
        except OSError:
            pass
        if time.monotonic() > deadline:
            raise SystemExit("El modelo inicial no quedó listo.")
        time.sleep(5)
    compose = compose_command()

    def identity():
        return subprocess.check_output(["docker", "inspect", "-f", "{{.Id}} {{.State.Pid}} {{.RestartCount}}",
                                        container_id(compose, "agent-api"), container_id(compose, "llama")], text=True).splitlines()
    before = identity()
    api, llama = container_id(compose, "agent-api"), container_id(compose, "llama")
    command = ["docker", "run", "--rm", "--name", "biblioteca-switch-smoke", "--network", inference_network(api, llama),
               "--env-file", str(PROJECT / "Backend/.env"), "--env-file", str(ROOT / ".env"),
               "-e", "AGENT_URL=http://agent-api:8000", "-v", f"{PROJECT / 'Backend'}:/app:ro",
               "-v", f"{ROOT / 'tests'}:/validation:ro", "-v", f"{args.snapshot.resolve()}:/catalog.json:ro",
               "harvest-backend", "python", "/validation/smoke_model_switch.py", "/catalog.json"]
    start = time.monotonic()
    maximum_resident = maximum_children = 0
    with (output / "respuestas.jsonl").open("w") as log, (output / "procesos.jsonl").open("w", buffering=1) as metrics:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        try:
            while process.poll() is None:
                listing = subprocess.check_output(["docker", "top", llama, "-eo", "pid,rss,args"], text=True)
                children = []
                for line in listing.splitlines()[1:]:
                    pid, rss, command_line = line.split(None, 2)
                    if "llama-server" in command_line and "--models-preset" not in command_line:
                        children.append({"pid": int(pid), "rss_mib": round(int(rss) / 1024, 2)})
                resident = sum(child["rss_mib"] > 256 for child in children)
                maximum_resident = max(maximum_resident, resident)
                maximum_children = max(maximum_children, len(children))
                metrics.write(json.dumps({"segundos": round(time.monotonic() - start, 3), "procesos": children,
                                          "modelos_residentes": resident}) + "\n")
                if time.monotonic() - start > 21600:
                    raise TimeoutError("La prueba superó seis horas.")
                time.sleep(2)
        finally:
            if process.poll() is None:
                subprocess.run(["docker", "stop", "-t", "10", "biblioteca-switch-smoke"], check=False)
                process.wait(timeout=30)
    after = identity()
    result = {"codigo": process.returncode, "segundos": round(time.monotonic() - start, 3),
              "max_modelos_residentes": maximum_resident, "max_procesos_hijos": maximum_children,
              "identidad_antes": before, "identidad_despues": after, "api_y_router_estables": before == after}
    events = []
    for line in (output / "respuestas.jsonl").read_text().splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            events.append(event)
    queries = [event for event in events if event.get("evento") == "consulta"]
    result["consultas"] = [{"modelo": event["modelo"], "segundos": event["segundos"],
                           "estado": event["respuesta"]["estado"], "contrato_valido": event["contrato_valido"]}
                          for event in queries]
    result["cambios"] = [event for event in events if event.get("evento") == "cambio_fin"]
    result["respuestas_iguales_en_smoke"] = len(queries) == 2 and queries[0]["respuesta"] == queries[1]["respuesta"]
    (output / "resultado.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)
    assert process.returncode == 0 and maximum_resident <= 1 and before == after


if __name__ == "__main__":
    main()
