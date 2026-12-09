# Modal para pruebas de calidad

## Decisión vigente

Las pruebas de calidad del agente se ejecutan **exclusivamente en Modal GPU**
sobre una **copia exacta** del código bajo evaluación. No se ejecutan pruebas
locales de modelo ni los 30 casos con `local-qwen`: el Qwen local deja de ser
criterio de aceptación.

La garantía experimental es esta:

1. se fija un commit y se calculan las huellas de los archivos que se van a
   probar;
2. se construye una copia exacta desde ese commit en un contenedor aislado;
3. la copia se ejecuta en Modal con modelo, dataset y catálogo fijados;
4. se conservan entradas, trazas, salidas crudas, métricas y evaluación por
   caso;
5. la aceptación se decide con la corrida completa de los 30 casos en Modal.

Cambiar cualquier archivo después de fijar el commit invalida la corrida. El
informe declara commit, hashes, proveedor, modelo, GPU/runtime, dataset,
catálogo e IDs ejecutados. `local-qwen` queda como herramienta histórica, no
como puerta de aceptación.

## Seguridad y autenticación

Los Servers privados requieren un Proxy Token con prefijos `wk-` / `ws-`.
No usar los pares API `ak-` / `as-` del CLI como credenciales del endpoint.
Los secretos deben almacenarse fuera del repositorio y fuera de logs, trazas
y artefactos de calidad.

## Infraestructura

El servidor de prueba está en `Agent/tests/modal/modal_qwen.py`. Utiliza vLLM
con `Qwen/Qwen3-4B-Instruct-2507`, eligiendo entre L4, L40S o A10G según
disponibilidad, y volúmenes para caché. La exposición es privada por defecto.

Los scripts se encuentran en `Agent/tests/modal/`:

- `modal_qwen.py`: despliegue del servidor OpenAI-compatible.
- `modal_eval.sh deploy`: despliega el servicio.
- `modal_eval.sh url`: muestra el estado/descripción del despliegue.
- `modal_eval.sh smoke`: abre una ejecución de validación.

## Ejecución obligatoria

- Muestra rápida: CASE-001, CASE-002, CASE-004, CASE-024 y CASE-026.
- Dataset completo: CASE-001 a CASE-030. Es la corrida de aceptación.
- Conversación independiente por caso.
- Mantener prompt, dataset, umbrales y contrato sin cambios durante la prueba.
- No cargar los casos ni sus referencias en RAG.
- Ejecutar la copia exacta del commit, no una reconstrucción manual ni un
  worktree con cambios sin commitear.

## Evidencia obligatoria

Guardar bajo `quality-runs/<run-id>/`:

- proveedor/modelo/checkpoint, cuantización y GPU;
- runtime y commit;
- dataset/catálogo/snapshot;
- huellas de la copia exacta y del diff, si aplica;
- trazas y salida cruda/parseada;
- latencia y consumo;
- IDs ejecutados y pendientes;
- decisión y limitaciones.
