# Errores críticos vigentes — selección de programas

- **Fecha:** 2026-12-08
- **Run:** `rag-search-2026-12-07-001`
- **Simulación:** `full-30-modal-01` (30 casos, `modal-qwen`)
- **Código evaluado:** `3d079e7`
- **Estado:** **ABIERTO — no corregido en este PR**
- **Impacto:** la corrida completa en Modal obtuvo `FAIL` exploratorio por
  **8 fallos críticos** de programa académico, aunque el promedio fue 87,47/100
  y ningún caso quedó por debajo de 70.

## Resumen

La cadena de búsqueda conserva el tema en 28 de 30 casos y la sintaxis es
compatible con las plataformas. El defecto está en la **recomendación de
programas**: el mapeo `dominio → área → programa` es demasiado grueso y asigna
especializaciones que no corresponden al tema.

| Caso | Programa(s) seleccionado(s) | Programa pertinente en el catálogo | Por qué es crítico |
|---|---|---|---|
| CASE-001 | 36 gerencia y auditoría de la calidad en salud | No hay programa de nutrición; enfermería (7) es la opción más cercana | Programa de gestión/auditoría para dieta mediterránea y prevención cardiovascular |
| CASE-002 | 36, 14 | 14 ingeniería de sistemas | 36 queda primero para IA en imagen de cáncer de mama |
| CASE-003 | 36, 25 | 25 trabajo social | 36 es ajeno a determinantes sociales de salud mental |
| CASE-004 | 36 | 7 enfermería | Único programa para COVID-19 y atención primaria; enfermería existe y no se alcanza |
| CASE-005 | 36 | 7 enfermería, 31 regencia de farmacia | Único programa para resistencia antimicrobiana |
| CASE-011 | 4, 32, 39 | 4 comunicación, 32 analítica | 39 (educación para población afectada por el conflicto armado) es ajeno a redes sociales y polarización |
| CASE-014 | 39, 22 | No hay programa de estudios urbanos | 39 y 22 (educación/conflicto y educación comunitaria) para gentrificación y cohesión social |
| CASE-028 | 31, 41, 36 | 41 ciencias biológicas | 36 es ajeno a plegamiento de proteínas y neurodegeneración |

## Causa raíz

1. El área `610 medicina y salud` solo contiene los programas 36 y 37
   (gerencia/auditoría de calidad y seguridad y salud en el trabajo). Enfermería
   (`610.73`) y farmacia (`615`) viven en áreas separadas y no se alcanzan desde
   el dominio «medicina y salud».
2. El área `303.6 conflictos sociales` contiene al programa 39, que se aplica a
   polarización mediática y gentrificación.
3. Cuando no existe un programa específico, el agente recomienda una
   especialización de gestión en lugar de abstenerse de recomendar programas.

El agente **no inventa IDs ni relaciones**: aplica una regla editorial explícita
del catálogo. El problema es de cobertura y granularidad del mapeo.

## Qué no es la causa

- No es una regresión del gate educativo de exp-07/08/09. En `CASE-024` la
  faceta educativa se rechaza correctamente y el programa 52 no aparece. En
  `CASE-030` (videojuegos educativos) la educación legítima se conserva.
- No es un fallo de sintaxis: las cadenas usan `AND` y `index.language:` conforme
  a la configuración de DOAJ.
- No es un fallo de transporte ni de completitud: 30/30 casos ejecutados, 30/30
  con dos inferencias y HTTP 200.

## Corrección propuesta (para el analista)

1. Revisar el mapeo de salud: incluir enfermería y farmacia en el dominio de
   salud, o no recomendar programa cuando solo exista una especialización de
   gestión.
2. Revisar `303.6 conflictos sociales`: no debe cubrir polarización mediática ni
   gentrificación. Si no hay programa pertinente, abstenerse.
3. Añadir una prueba de no regresión con los 30 casos para medir el efecto de
   cualquier cambio de mapeo, sin cargar el dataset al RAG.
4. Reejecutar la copia exacta en Modal y volver a evaluar con la rúbrica de
   [08](08_AGENTE_EVALUADOR.md).

## Evidencia

- `quality-runs/rag-search-2026-12-07-001/coordinator-checkpoint-full-30.md`
- `quality-runs/rag-search-2026-12-07-001/modal-evaluation/iter-01-exp-05-20261208-02/full-dataset-01/simulation/modal-30/evaluation/evaluation-report.md`
- `quality-runs/.../full-dataset-01/simulation/modal-30/evaluation/scores.json`
- `quality-runs/.../full-dataset-01/simulation/modal-30/traces/` (30 trazas)
- `Agent/resources/catalog/disciplinary_policy.json`
- Catálogo digest `b52043360f3603a693493661630d10fd314c947872be09cc193ede69605fae43`

## Criterio de cierre

El error se cierra cuando una corrida completa de los 30 casos en Modal, sobre
una copia exacta del commit corregido, obtiene:

- promedio global ≥ 80;
- cada caso ≥ 70;
- **cero fallos críticos**;
- 30/30 casos ejecutados y evaluables.
