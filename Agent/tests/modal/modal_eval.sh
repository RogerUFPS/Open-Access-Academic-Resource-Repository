#!/usr/bin/env sh
set -eu

ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/../../.." && pwd)"
DOCKER="${DOCKER:-docker}"
MODAL_CLI_IMAGE="${MODAL_CLI_IMAGE:-biblioteca-agent-api:latest}"
MODAL_CONFIG_FILE="${MODAL_CONFIG_FILE:-$HOME/.modal.toml}"
APP="$ROOT/Agent/tests/modal/modal_qwen.py"

if [ "$#" -lt 1 ]; then
  echo "Uso: modal_eval.sh deploy|url|smoke" >&2
  exit 2
fi

ACTION="$1"
shift
if [ "$#" -gt 0 ]; then
  echo "La accion no admite argumentos adicionales." >&2
  exit 2
fi

if [ ! -r "$MODAL_CONFIG_FILE" ]; then
  echo "No se puede leer el perfil Modal configurado." >&2
  exit 2
fi

case "$ACTION" in
  deploy)
    set -- deploy --stream-logs /workspace/Agent/tests/modal/modal_qwen.py
    ;;
  url)
    set -- app info biblioteca-qwen-modal-tests
    ;;
  smoke)
    set -- run /workspace/Agent/tests/modal/modal_qwen.py
    ;;
  *)
    echo "Accion no soportada: $ACTION" >&2
    exit 2
    ;;
esac

exec "$DOCKER" run --rm --network=bridge \
  --user "$(id -u):$(id -g)" \
  --env HOME=/app \
  --env PYTHONDONTWRITEBYTECODE=1 \
  --env MODAL_ENVIRONMENT \
  --env MODAL_PROXY_TOKEN_ID \
  --env MODAL_PROXY_TOKEN_SECRET \
  --mount "type=bind,src=$ROOT,dst=/workspace,readonly" \
  --mount "type=bind,src=$MODAL_CONFIG_FILE,dst=/app/.modal.toml,readonly" \
  --workdir /workspace \
  --entrypoint sh "$MODAL_CLI_IMAGE" -c '
    set -eu
    python -m pip install --quiet --target /tmp/modal-site modal==1.7.0
    PYTHONPATH=/tmp/modal-site exec python -m modal "$@"
  ' modal-cli "$@"
