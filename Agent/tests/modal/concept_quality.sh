#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 4 ]]; then
    echo "Uso: bash Agent/tests/modal/concept_quality.sh COMMIT DATASET_JSONL CATALOGO_JSON SALIDA_JSONL [--group ... | --ids ...]" >&2
    exit 2
fi

revision=$(git rev-parse --verify "$1^{commit}")
dataset=$(realpath "$2")
catalog=$(realpath "$3")
output=$4
shift 4
root=$(git rev-parse --show-toplevel)
config=${MODAL_CONFIG_FILE:-"$root/.modal.toml"}
historical="$root/quality-runs"
set -o noclobber

git -C "$root" archive "$revision" Agent |
    docker run --rm -i --network biblioteca_services --user "$(id -u):$(id -g)" \
        --env-file "$root/Agent/.env" --env HOME=/app --env MODAL_CONFIG_PATH=/app/.modal.toml \
        --env MODAL_ENVIRONMENT="${MODAL_ENVIRONMENT:-main}" \
        --env MODAL_TOKEN_ID --env MODAL_TOKEN_SECRET --env AGENT_MODEL_NAME=qwen \
        --env AGENT_EMBEDDINGS_URL=http://agent-embeddings:8000 --env PYTHONDONTWRITEBYTECODE=1 \
        --mount "type=bind,src=$config,dst=/app/.modal.toml,readonly" \
        --mount "type=bind,src=$dataset,dst=/cases.jsonl,readonly" \
        --mount "type=bind,src=$catalog,dst=/catalog.json,readonly" \
        --mount "type=bind,src=$historical/rag-search-2026-12-11-eight-terms,dst=/rpc,readonly" \
        --mount "type=bind,src=$historical/rag-search-2026-12-11-dataset-revision,dst=/probe,readonly" \
        --entrypoint sh biblioteca-agent-api:latest -ec '
            temporary=$(mktemp -d)
            tar -xf - -C "$temporary"
            cp /catalog.json "$temporary/Agent/catalog.json"
            python -m pip install --quiet --no-cache-dir --disable-pip-version-check --target /tmp/modal-site modal==1.7.0
            export PYTHONPATH="/tmp/modal-site:$temporary/Agent/src:$temporary/Agent/tests/evaluation:/probe:/rpc"
            python "$temporary/Agent/tests/evaluation/concept_quality.py" \
                run /cases.jsonl --catalog "$temporary/Agent/catalog.json" --revision "$@"
        ' modal-quality "$revision" "$@" > "$output"
