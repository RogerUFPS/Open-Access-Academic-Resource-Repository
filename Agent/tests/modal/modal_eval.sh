#!/usr/bin/env sh
set -eu

ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/../../.." && pwd)"
MODAL_CLI="${MODAL_CLI:-modal}"
APP="$ROOT/Agent/tests/modal/modal_qwen.py"

if [ "$#" -lt 1 ]; then
  echo "Uso: modal_eval.sh preflight|deploy|url|smoke|evaluate [opciones]" >&2
  exit 2
fi

case "$1" in
  preflight)
    cd "$ROOT"
    exec "$MODAL_CLI" run "$APP" --mode preflight
    ;;
  deploy)
    cd "$ROOT"
    exec "$MODAL_CLI" deploy "$APP"
    ;;
  url)
    cd "$ROOT"
    exec "$MODAL_CLI" app show biblioteca-qwen-modal-tests
    ;;
  smoke)
    cd "$ROOT"
    exec "$MODAL_CLI" run "$APP"
    ;;
  evaluate)
    shift
    cd "$ROOT"
    exec "$MODAL_CLI" run "$APP" --mode evaluate "$@"
    ;;
  *)
    echo "Accion no soportada: $1" >&2
    exit 2
    ;;
esac
