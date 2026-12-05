# Línea base de la etapa 1

Fecha: 2026-12-04. Alcance: servicio actual, reglas deterministas y contratos.

## Entorno y procedimiento

- Imagen disponible: `biblioteca-agent-api:latest`, identificador
  `sha256:a46912d3c10c66edae81a297543f566f8dec818293033c3f1225247cb255e5f3`.
- Python 3.11 de la imagen; código, scripts, recursos y pruebas del espacio de
  trabajo montados en solo lectura. Los datos temporales quedan en el contenedor.
- Red externa deshabilitada con `--network none`. Algunas pruebas usan HTTP de
  bucle local dentro del contenedor para simular transporte y Backend.
- No se inició inferencia, no se descargaron modelos y no se modificaron datos
  del Backend ni servicios desplegados.
- Comando completo reproducible en el [plan](plan_mejoras_agente.md).

## Resultados

| Ejecución | Resultado | Tiempo comunicado por unittest |
| --- | --- | --- |
| `python -m unittest discover -s tests -v` | 172 pruebas: 170 correctas, un fallo y un error por expectativas antiguas del modelo de 8B. | 164,715 s |
| `python -m unittest discover -s tests -p test_tools.py -v`, tras corregir esas expectativas | 22 pruebas correctas, incluidas las dos afectadas. | 7,511 s |
| Validación del corpus nuevo | JSON válido; 20 IDs únicos; referencias válidas y cobertura de las 16 reglas. | No se midió |
| Diagnósticos del editor y `git diff --check` | Sin errores en los archivos revisados. | No se midió |

Se conservan ambos resultados: no se afirma una nueva ejecución completa de 172
pruebas tras la corrección. Las otras 150 pruebas quedaron correctas en la
ejecución completa y no se cambió el código que ejercitan.

Los dos casos desactualizados estaban en [test_tools.py](../tests/test_tools.py):
uno esperaba aceptar el alias `qwen3:8b` y otro esperaba enviar a inferencia
`biblioteca-qwen3-8b`. Ahora comprueban los nombres públicos y el identificador
servido por la configuración activa. Se conserva el rechazo de un modelo ajeno,
la llamada única y el uso obligatorio de la herramienta estructurada. No se
cambió código de producción para hacer pasar esas pruebas.

## Qué respalda esta línea base

| Evidencia | Garantía acotada que se verificó |
| --- | --- |
| [test_backend_protocol.py](../tests/test_backend_protocol.py) | Aislamiento de snapshots concurrentes y comprobación de su huella; ausencia de catálogo impide ejecutar inferencia. |
| [test_flow_regressions.py](../tests/test_flow_regressions.py) | Conservación de restricciones, población, exclusiones y símbolos técnicos; seguimiento estructurado y tema nuevo sin herencia de filtros. |
| [test_disciplinary.py](../tests/test_disciplinary.py) | No inventar respaldo por área amplia, herramientas o población; mantener aspectos sin cobertura; relaciones aplicadas sobre catálogo controlado. |
| [test_classification_flow.py](../tests/test_classification_flow.py) | Selección fundamentada con interpretación controlada, preguntas de aclaración y manejo de filtros/capacidades. |
| [test_tools.py](../tests/test_tools.py) | Contratos de herramientas y respuestas, carga atómica del RAG actual, modelo activo y rechazo de IDs desconocidos. |
| [test_evaluation.py](../tests/test_evaluation.py) | El evaluador detecta falsos positivos y restricciones incumplidas; ejecución real requiere elección explícita. |

Las pruebas de aislamiento del snapshot no prueban por sí solas el aislamiento
completo entre usuarios en el Backend. Ese flujo concurrente se exige en A10 del
[corpus de aceptación](../tests/evaluation/acceptance_business_cases.json).

## Brechas que siguen pendientes

1. RAG vectorial, permisos, administración, dependencias, revisiones y semillas
   borrador idempotentes todavía no implementados.
2. El estado actual no cuenta dos rondas de aclaración ni representa su cierre.
3. La cadena genérica puede repetir el tema; faltan equivalentes seguros y
   planificación de alternativas por plataforma.
4. Falta calibrar similitud con ejemplos positivos y negativos, comprobar
   recuperación multilingüe y medir consumo de CPU/memoria con E5.
5. Los 20 escenarios nuevos son criterios de aceptación futuros, no 20 pruebas
   funcionales superadas. La aprobación humana del RAG tampoco se ha ejecutado.
6. No se evaluó la calidad de respuestas del modelo real ni el funcionamiento
   integral con Frontend y Backend desplegados en esta etapa documental.

La etapa 1 deja definidos los criterios y una referencia verificable del
comportamiento existente. Las brechas anteriores se implementarán y verificarán
en las etapas correspondientes del [plan](plan_mejoras_agente.md).
