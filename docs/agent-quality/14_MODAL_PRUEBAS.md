# Modal para pruebas de calidad

## Decisión vigente

La corrida canónica ejecuta los 30 casos sobre una copia exacta del commit bajo
evaluación, dentro de una función GPU efímera de Modal. El Agente y vLLM corren
en el mismo contenedor; no se expone el servidor de inferencia al público ni se
copian tokens Proxy a la aplicación.

1. Fijar el commit local y sus hashes.
2. Ejecutar `preflight` sin GPU para construir la imagen y comprobar dependencias
   e imports. El preflight no descarga pesos del modelo.
3. Construir en Modal la imagen con código del Agente, recursos y harness de ese
   commit.
4. Leer el dataset y el snapshot de catálogo fijados como entradas.
5. Ejecutar CASE-001…CASE-030 en secuencia, como conversaciones independientes.
6. Guardar trazas completas y reporte Markdown bajo `quality-runs/<run-id>/`.

La corrida técnica no equivale por sí sola a aceptación semántica. Las
referencias y caveats no se envían al modelo ni se cargan en RAG.

## Modelo y runtime

`Agent/tests/modal/modal_qwen.py` ejecuta `Qwen/Qwen3-4B-Instruct-2507` mediante
vLLM y Modal selecciona una GPU L4, L40S o A10G. El servicio HTTP privado
existente queda reservado para comprobaciones `deploy`, `url` y `smoke`; la
corrida del dataset usa una función Modal con vLLM en loopback y un máximo de
16,384 tokens de contexto. La instalación de paquetes usa pip (no la imagen
helper de uv en GHCR que bloqueó la construcción anterior).

## Ejecución obligatoria

Primero, desde Docker, ejecutar `Agent/tests/modal/modal_eval.sh preflight` y
confirmar `status: ready`. Después, desde el worktree limpio, verificar
`git rev-parse HEAD` contra el SHA que se pasará al comando:

```bash
Agent/tests/modal/modal_eval.sh evaluate \
  --cases-file docs/agent-quality/07_DATASET_EVALUACION.md \
  --snapshot-file quality-runs/<run-id>/catalog-binding/public-catalog-snapshot.json \
  --output-file quality-runs/<run-id>/modal/modal-traces.jsonl \
  --commit-sha <40-hex-commit>
```

Ejecutar la CLI exclusivamente dentro de Docker y montar el perfil de
autenticación de solo lectura; no instalar herramientas en el host. La CLI
toma la autenticación del perfil configurado. No registrar, imprimir ni guardar
sus tokens. El runner valida el formato del SHA y fija el dataset, catálogo,
perfil servido y proveedor; el coordinador comprueba que el SHA coincide con
el HEAD limpio antes de lanzar la función.

El snapshot debe provenir de `GET /api/agent/v1/snapshot/`, la vista pública
canónica del Agente. No usar exportaciones raw de `/api/platforms/public/` y
`/api/journals/public/`: su envoltura y campos no corresponden al contrato que
consume el runtime. La función rechaza dataset o catálogo incompatibles antes
de cargar el modelo o reservar GPU.

## Evidencia

Guardar bajo `quality-runs/<run-id>/`:

- commit y huellas de dataset, catálogo y pipeline;
- modelo, GPU Modal, runtime e IDs ejecutados;
- trazas JSONL y salida Markdown con prompt y cadenas por caso;
- latencia, contrato y errores técnicos;
- evaluación semántica independiente, o `NOT_RUN` si aún no se hizo;
- limitaciones de la vinculación parcial del catálogo.
