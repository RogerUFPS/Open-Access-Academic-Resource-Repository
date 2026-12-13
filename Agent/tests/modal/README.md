# Modal - pruebas de inferencia GPU

Modal se usa exclusivamente para ejecutar las pruebas completas o la muestra
rápida con GPU. No reemplaza el proveedor llama.cpp local, no cambia el
servicio `agent-api` ni se activa accidentalmente en producción.

## Identidad

- Modelo de prueba: `Qwen/Qwen3-4B-Instruct-2507`
- Nombre servido: `biblioteca-qwen3-4b-instruct-2507`
- GPUs admitidas: NVIDIA L4, L40S o A10G; Modal selecciona una disponible
- Runtime: vLLM OpenAI-compatible
- Perfil CLI: configuración local de Modal

La GPU usa pesos no cuantizados del modelo. La ejecución local conserva su
GGUF Q4_K_M existente y no demuestra equivalencia de calidad con Modal.

## Configuración y despliegue con Docker

El proyecto ejecuta comandos y pruebas mediante Docker. El contenedor temporal
monta el repositorio y `~/.modal.toml` como solo lectura; instala la versión
documentada del CLI, pero no copia ni imprime las credenciales:

```bash
docker run --rm --network=bridge \
  --user "$(id -u):$(id -g)" \
  --env HOME=/app \
  --mount type=bind,src="$PWD",dst=/workspace,readonly \
  --mount type=bind,src="$HOME/.modal.toml",dst=/app/.modal.toml,readonly \
  --workdir /workspace \
  --entrypoint sh biblioteca-agent-api:latest -c \
  'python -m pip install --quiet --target /tmp/modal-site modal==1.7.0 && PYTHONPATH=/tmp/modal-site python -m modal deploy --stream-logs Agent/tests/modal/modal_qwen.py'
```

Para comprobar el perfil CLI antes del despliegue:

```bash
docker run --rm --network=bridge \
  --user "$(id -u):$(id -g)" \
  --env HOME=/app \
  --mount type=bind,src="$PWD",dst=/workspace,readonly \
  --mount type=bind,src="$HOME/.modal.toml",dst=/app/.modal.toml,readonly \
  --workdir /workspace \
  --entrypoint sh biblioteca-agent-api:latest -c \
  'python -m pip install --quiet --target /tmp/modal-site modal==1.7.0 && PYTHONPATH=/tmp/modal-site python -m modal profile current && PYTHONPATH=/tmp/modal-site python -m modal app list --limit 10'
```

El script `modal_eval.sh` envuelve estos comandos y admite `preflight`,
`deploy`, `url`, `smoke` y `evaluate`. `preflight` construye la imagen de
evaluación y verifica dependencias e imports sin descargar los pesos del modelo
ni pedir GPU. Proceder a `evaluate` solo si el preflight termina con
`status: ready`. La imagen usa `pip` para evitar la capa helper de uv en GHCR
que bloqueó la corrida previa.

El catálogo de entrada debe ser el snapshot canónico `AgentSnapshotView`
(`GET /api/agent/v1/snapshot/`), no un scrape raw de plataformas y revistas.
La función valida los 30 casos y el esquema del snapshot antes de iniciar vLLM
o solicitar una GPU.

No usar `modal setup` sin interacción explícita: si la autenticación no sirve,
preparar un perfil nuevo mediante el flujo oficial y mantener sus valores fuera
del repositorio y los logs. El servidor de inferencia se debe inspeccionar con:

```bash
python -m modal app info biblioteca-qwen-modal-tests
```

El script `modal_eval.sh url` ejecuta este comando; no existe el subcomando
`modal app show`.

Al desplegar aparece una URL HTTPS OpenAI-compatible. Configurarla solo en el
entorno efímero de pruebas como `AGENT_INFERENCE_BASE_URL=<URL>/v1`, sin activar el
modelo local ni modificar `.env` de producción. No persistir la URL en logs ni
evidencias sin sanear.

El servidor es privado por defecto (`unauthenticated=False`). Los requests
OpenAI-compatible deben usar un Proxy Token con `Authorization: Bearer
<token_id>.<token_secret>` como API key del cliente, o los headers separados
`Modal-Key` y `Modal-Secret`. El token API CLI (`ak/as`) no es Proxy Token
(`wk/ws`). Mantener las variables efímeras y no compartirlas en trazas,
informes o salidas del shell.

## Dataset completo

La corrida canónica ejecuta el código del Agente dentro de una función GPU de
Modal y vLLM en el mismo contenedor. No requiere publicar el servidor ni copiar
tokens Proxy al endpoint. Utiliza hasta 16,384 tokens de contexto y enlaza
vLLM a loopback. Debe ejecutarse desde el commit local exacto que se evalúa;
verificar `git rev-parse HEAD` antes de invocarla:

```bash
Agent/tests/modal/modal_eval.sh evaluate \
  --cases-file docs/agent-quality/07_DATASET_EVALUACION.md \
  --snapshot-file quality-runs/<run-id>/catalog-binding/public-catalog-snapshot.json \
  --output-file quality-runs/<run-id>/modal/modal-traces.jsonl \
  --commit-sha <40-hex-commit>
```

La función ejecuta CASE-001…CASE-030 en secuencia, con conversación
independiente y sin cargar las referencias del dataset en RAG. Conserva trazas
JSONL y genera `modal-results.md` junto al archivo de salida. Los resultados
semánticos requieren evaluación independiente; la ejecución técnica por sí
sola no es aceptación.

## Alcance

El servidor OpenAI-compatible y los comandos `deploy`, `url` y `smoke` siguen
disponibles para validaciones del servicio. La corrida `evaluate` es la vía
canónica para el dataset completo. Los modos `local-qwen`, `stub` y `replay`
conservan su alcance original.

El preflight y la corrida completa son efímeros. El volumen persistente se
limita a las cachés de Hugging Face y vLLM; las trazas y el Markdown se escriben
en la carpeta de evidencias montada desde Docker.

- `local-qwen`: hardware del propietario, ejecución real local.
- `modal-qwen`: Agente y modelo real en GPU de Modal.
- `stub/replay`: integración técnica; no acredita calidad de generación.
