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

## Configuración

Ejecutar la CLI exclusivamente dentro de Docker, con `modal==1.7.0` y el
perfil montado de solo lectura en `/root/.modal.toml`. No imprimir ni copiar
sus tokens. Desde la raíz del worktree limpio:

```bash
docker run --rm --network host --user 0:0 \
  --mount type=bind,src="$PWD",dst=/repo,readonly \
  --mount type=bind,src="$HOME/.modal.toml",dst=/root/.modal.toml,readonly \
  --workdir /repo biblioteca-agent-api:latest sh -c \
  'python -m pip install --no-cache-dir modal==1.7.0 && Agent/tests/modal/modal_eval.sh preflight'
```

`preflight` construye la imagen de evaluación y verifica dependencias e
imports sin descargar los pesos del modelo ni pedir GPU. La imagen usa `pip`
para evitar la capa helper de uv en GHCR que bloqueó la corrida previa.
Proceder a `evaluate` solo si el preflight termina con `status: ready`.

El catálogo de entrada debe ser el snapshot canónico `AgentSnapshotView`
(`GET /api/agent/v1/snapshot/`), no un scrape raw de plataformas y revistas.
La función valida los 30 casos y el esquema del snapshot antes de iniciar vLLM
o solicitar una GPU.

Desplegar el servidor:

```bash
Agent/tests/modal/modal_eval.sh deploy
```

Al desplegar aparece una URL HTTPS OpenAI-compatible. Configurarla solo en el
entorno efímero de pruebas como `AGENT_INFERENCE_BASE_URL`, sin activar el
modelo local ni modificar `.env` de producción.

El servidor es privado por defecto (`unauthenticated=False`). El acceso debe
realizarse desde el perfil Modal autenticado o desde un cliente que aplique el
mecanismo de autenticación del despliegue. No publicar una URL pública ni
compartir credenciales en trazas o informes.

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
