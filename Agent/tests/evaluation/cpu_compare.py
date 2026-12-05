"""Evalúa los tres perfiles GGUF ligeros secuencialmente en Docker CPU.

No escribe en la DB ni conserva chats. Reutiliza el cliente/validador Backend,
el snapshot público y los mismos casos para los tres perfiles.
Los plazos amplios permiten medir hosts lentos sin reducir contexto ni esquemas.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import time
import re

from compose_runtime import compose_command, container_id, inference_network

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT.parent


def write_json(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2))
    temporary.replace(path)


def memory():
    values = {}
    for line in Path('/proc/meminfo').read_text().splitlines():
        key, value, *_ = line.split()
        values[key.rstrip(':')] = int(value)
    return {'disponible_mb': round(values['MemAvailable'] / 1024, 2),
            'swap_usada_mb': round((values['SwapTotal'] - values['SwapFree']) / 1024, 2)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', type=Path, required=True, help='Snapshot público actual para los tres perfiles.')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--variant', action='append', metavar='ID=PERFIL.env',
                        help='Ejecutar solo estos perfiles; por defecto Qwen, Qwen3 y Qwen3.5 Q4_K_M.')
    args = parser.parse_args()
    variants = [('qwen', 'qwen.env'), ('qwen3', 'qwen3.env'), ('qwen35', 'qwen35.env')]
    if args.variant:
        variants = []
        for value in args.variant:
            if not re.fullmatch(r'[a-z0-9-]+=[a-z0-9-]+\.env', value):
                parser.error('--variant debe tener formato ID=PERFIL.env')
            variant, profile = value.split('=', 1)
            if any(key == variant for key, _ in variants):
                parser.error('Los identificadores de variante deben ser únicos')
            if not (ROOT / 'deploy/models' / profile).is_file():
                parser.error(f'No existe el perfil {profile}')
            variants.append((variant, profile))
    output = (args.output or ROOT / 'data' / ('comparacion-cpu-' + dt.datetime.now().strftime('%Y%m%d-%H%M%S'))).resolve()
    if (output / 'estado.json').exists():
        raise SystemExit('El directorio ya contiene una comparación; seleccione otro --output para conservar la evidencia.')
    output.mkdir(parents=True, exist_ok=True)
    snapshot = args.snapshot.resolve()
    if not snapshot.is_file():
        raise SystemExit('Falta el snapshot público para comparar los perfiles')
    override = output / 'compose.evaluation.json'
    benchmark_env = output / 'benchmark.env'
    benchmark_env.write_text('AGENT_INFERENCE_TIMEOUT_SECONDS=14400\n'
                             'AGENT_MODEL_STATE_PATH=/tmp/benchmark-active-model.json\n'
                             'LLAMA_ARG_THREADS_BATCH=4\nLLAMA_ARG_CTX_SIZE=8192\nLLAMA_ARG_N_PARALLEL=1\n')
    write_json(override, {'services': {
        'agent-api': {'env_file': [str(benchmark_env)]},
        'llama': {'env_file': [str(benchmark_env)],
                  'healthcheck': {'retries': 480, 'start_period': '60s'}}}})
    compose = [*compose_command(), '-f', str(override)]
    state = {'inicio_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
             'imagen': 'biblioteca-llama-cpu:918fe468d', 'threads_batch': 4,
             'contexto': 8192, 'slots': 1, 'resultados': {}}
    metrics = (output / 'recursos.jsonl').open('a', buffering=1)

    def phase(variant, label):
        state.update(variante=variant, fase=label, actualizado_utc=dt.datetime.now(dt.timezone.utc).isoformat())
        write_json(output / 'estado.json', state)
        print(json.dumps({'variante': variant, 'fase': label}), flush=True)

    def execute(command, log, environment, variant, limit, append=False):
        started = time.monotonic()
        with log.open('a' if append else 'w') as stream:
            process = subprocess.Popen(command, cwd=PROJECT, env=environment, stdout=stream, stderr=subprocess.STDOUT)
            model_pid = None
            next_inspect = 0
            while process.poll() is None:
                row = {'variante': variant, 'fase': state['fase'], 'epoch': time.time(), **memory()}
                if time.monotonic() > next_inspect:
                    next_inspect = time.monotonic() + 60
                    try:
                        # El PID principal es el router. Medir al proceso de
                        # inferencia residente, no solo al supervisor ligero.
                        info = subprocess.check_output(['docker', 'top', container_id(compose, 'llama', environment),
                            '-eo', 'pid,args'], stderr=subprocess.DEVNULL, timeout=5, text=True)
                        pids = [int(line.split()[0]) for line in info.splitlines()[1:]
                                if '--models-preset' not in line and 'llama-server' in line]
                        model_pid = pids[-1] if pids else None
                    except (ValueError, RuntimeError, subprocess.SubprocessError):
                        model_pid = None
                if model_pid:
                    try:
                        status = dict((line.split(':', 1)[0], line.split(':', 1)[1].strip())
                                      for line in Path(f'/proc/{model_pid}/status').read_text().splitlines() if ':' in line)
                        row['modelo_rss_mb'] = round(int(status['VmRSS'].split()[0]) / 1024, 2)
                    except (OSError, KeyError):
                        pass
                metrics.write(json.dumps(row) + '\n')
                if time.monotonic() - started > limit:
                    process.terminate()
                    try:
                        process.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                    return 124, round(time.monotonic() - started, 3)
                time.sleep(5)
            return process.returncode, round(time.monotonic() - started, 3)

    try:
        for variant, profile in variants:
            env = dict(os.environ, MODEL_ENV_FILE=str(ROOT / 'deploy/models' / profile))
            phase(variant, 'inicio')
            result = state['resultados'][variant] = {'memoria_inicial': memory(), 'perfil': profile}
            phase(variant, 'arranque')
            code, seconds = execute([*compose, 'up', '-d', '--wait', '--wait-timeout', '7200', 'agent-api'],
                                    output / f'{variant}-arranque.log', env, variant, 7500)
            result.update(arranque_codigo=code, arranque_segundos=seconds)
            if code == 0:
                phase(variant, 'consultas')
                command = ['docker', 'run', '--rm', '--name', f'biblioteca-cpu-compare-{variant}',
                    '--network', inference_network(container_id(compose, 'agent-api', env), container_id(compose, 'llama', env)),
                    '--env-file', str(PROJECT / 'Backend/.env'),
                    '--env-file', str(ROOT / '.env'), '-e', 'AGENT_URL=http://agent-api:8000',
                    '-v', f'{PROJECT / "Backend"}:/app:ro', '-v', f'{ROOT / "tests"}:/validation:ro',
                    '-v', f'{snapshot}:/catalog.json:ro', 'harvest-backend',
                    'python', '/validation/smoke_backend_cpu.py', '/catalog.json', '--timeout', '28800']
                code, seconds = execute(command, output / f'{variant}-respuestas.jsonl', env, variant, 172800)
                result.update(consultas_codigo=code, consultas_segundos=seconds)
            phase(variant, 'cierre')
            execute([*compose, 'logs', '--no-color', 'llama', 'agent-api'], output / f'{variant}-servidor.log', env, variant, 60)
            execute([*compose, 'stop', '-t', '15', 'agent-api', 'llama'], output / f'{variant}-cierre.log', env, variant, 180)
            # Guardar resultados parciales antes de iniciar el siguiente modelo.
            write_json(output / 'estado.json', state)
        phase('evaluadas', 'completo')
    finally:
        # Limpieza también ante errores de ejecución. No elimina modelos ni volúmenes.
        for name in (f'biblioteca-cpu-compare-{variant}' for variant, _ in variants):
            subprocess.run(['docker', 'stop', '-t', '5', name], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=60, check=False)
        subprocess.run([*compose, 'stop', '-t', '15', 'agent-api', 'llama'], cwd=PROJECT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180, check=False)
        metrics.close()
    print(json.dumps(state, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
