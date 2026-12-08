# Modal para pruebas de calidad

## Decisión vigente

Las pruebas completas o masivas del dataset de evaluación pueden ejecutarse en
Modal GPU. Esta es una vía de inferencia exclusiva para evaluación. No modifica
la ejecución local `local-qwen`, que sigue usando llama.cpp/Qwen/Q4_K_M con el
backend Docker existente.

La vía Modal no convierte un resultado GPU en aceptación del modelo local. Los
informes deben declarar separadamente:

- proveedor `modal-qwen` o `local-qwen`;
- modelo y checkpoint exactos;
- cuantización o formato servido;
- GPU y runtime;
- IDs ejecutados;
- alcance técnico/exploratorio/local.

## Arquitectura

`Agent/tests/modal/modal_qwen.py` define un servidor OpenAI-compatible en Modal
con vLLM y una GPU A10G. El código del agente no debe importar Modal ni ejecutar
Modal en producción. La integración se limita a la capa de pruebas y al entorno
efímero de inferencia.

## Prueba rápida y dataset completo

- Muestra rápida fija: CASE-001, CASE-002, CASE-004, CASE-024 y CASE-026.
- Dataset completo: CASE-001 a CASE-030.
- Cada caso usa conversación independiente.
- No cargar referencias o prompts de evaluación en RAG.
- No modificar dataset, umbrales o prompts durante la ejecución.

## Evidencia obligatoria

Guardar resultados bajo `quality-runs/<run-id>/`, incluyendo:

- manifiesto con proveedor, checkpoint, GPU, runtime y commit;
- trazas por caso;
- salida cruda y parseada;
- métricas y latencia;
- diferencias frente a la ejecución local;
- comandos Docker/Modal reproducibles;
- estado `PASS`, `FAIL`, `BLOCKED` o `NOT_RUN`.
