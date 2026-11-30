"""Ejecuta un lote externo con plazo global y cierre en el mismo proceso.

Los comandos son listas JSON, sin shell implícito. La limpieza debe ser idempotente.
No puede garantizar cierre tras SIGKILL, caída del equipo o pérdida de red.
"""
import argparse
import json
import os
import signal
import subprocess
import sys


def command(value):
    result = json.loads(value)
    if not isinstance(result, list) or not result or not all(isinstance(s, str) and s for s in result):
        raise argparse.ArgumentTypeError('Se requiere una lista JSON de argumentos no vacíos')
    return result


def run_bounded(args, cleanup, seconds, cleanup_seconds=60):
    process = None
    code = 1
    previous = {}

    def interrupted(signum, frame):
        raise KeyboardInterrupt

    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            previous[sig] = signal.signal(sig, interrupted)
        process = subprocess.Popen(args, start_new_session=True)
        code = process.wait(timeout=seconds)
    except (subprocess.TimeoutExpired, KeyboardInterrupt):
        code = 124
        if process is not None:
            try:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=10)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                pass
            finally:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
    finally:
        # Una segunda interrupción no debe saltarse el cierre ya iniciado.
        for sig in previous:
            signal.signal(sig, signal.SIG_IGN)
        try:
            stopped = subprocess.run(cleanup, timeout=cleanup_seconds, check=False)
            if stopped.returncode:
                print('FALLÓ EL CIERRE: comprobar el recurso externo.', file=sys.stderr)
                code = 125
        except (OSError, subprocess.TimeoutExpired):
            print('NO SE PUDO CONFIRMAR EL CIERRE: comprobar el recurso externo.', file=sys.stderr)
            code = 125
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--command-json', type=command, required=True)
    parser.add_argument('--cleanup-json', type=command, required=True)
    parser.add_argument('--seconds', type=int, default=900)
    args = parser.parse_args()
    if not 1 <= args.seconds <= 1800:
        parser.error('El plazo debe estar entre 1 y 1800 segundos')
    return run_bounded(args.command_json, args.cleanup_json, args.seconds)


if __name__ == '__main__':
    sys.exit(main())
