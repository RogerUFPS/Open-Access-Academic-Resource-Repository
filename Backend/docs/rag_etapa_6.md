# Aclaración temprana y estado por búsqueda

Etapa 6 del [plan acordado](../../Agent/docs/plan_mejoras_agente.md).
La expansión de equivalentes y la planificación de cadenas corresponden a la
etapa 7; no se consideran implementadas por este cambio.

## Comportamiento

Antes de verificar disciplinas, seleccionar plataformas o construir cadenas,
el clasificador identifica si falta un dato que cambia materialmente la búsqueda.
La llamada estructurada exige una decisión explícita de suficiencia; omitirla
no equivale a una consulta clara. Si falta, se solicita corregir la clasificación
y se rechaza una respuesta que siga sin incluirla. Puede preguntar por un sentido,
objeto, propósito, método, población o contexto,
pero no exige completar todos esos campos. La brevedad y la falta de cobertura
no bastan para preguntar. Una consulta clara de fermentación microbiana no
necesita especie ni sustrato obligatorios.

Cada búsqueda conserva un identificador aleatorio, el tema, el idioma, los
programas y exclusiones, los filtros, las preguntas y aspectos ya consultados,
las interpretaciones pendientes y un contador limitado a dos rondas. Este estado
viaja en el contrato privado y se guarda en el análisis del turno del Backend;
no se incorpora al contrato público ni al RAG. No necesita otra migración.
El lector acepta estados antiguos sin los campos nuevos.

Una respuesta breve a la pregunta pendiente puede continuar el tema aunque no
empiece con «y» ni repita el contexto anterior. La conservación es extractiva:
se mantienen los términos y negaciones anteriores y se añade lo que realmente
aportó el usuario. «No sé» no se vuelve un término de búsqueda. Tampoco se
acepta una reformulación por tener simplemente las mismas palabras en otro
orden: podría cambiar el alcance de una negación. Si el contexto excede el
límite, se informa el fallo y se conserva el último turno válido, sin truncar
silenciosamente restricciones.

Una consulta autónoma sobre otro tema reinicia identificador, contador,
preguntas, programas y filtros. Cambiar el catálogo retira las referencias
anteriores a entidades y filtros, pero conserva el tema y el presupuesto de
preguntas de esa búsqueda. Un fallo de inferencia no reemplaza el último estado
completado correctamente del chat.

## Límite y salida conservadora

Todas las preguntas temáticas pasan por una misma comprobación, incluidas las
que se detectan más tarde durante la interpretación disciplinar:

- Como máximo dos preguntas por búsqueda.
- No se repite una pregunta idéntica o casi idéntica. Un aspecto ya consultado
  solo puede concretarse si el usuario aportó información nueva; se conserva
  el tema disponible cuando se formuló cada pregunta para comprobarlo.
- Rechazar más aclaraciones detiene las preguntas sin otra inferencia de intención.
  Una respuesta inequívoca de desconocimiento, tras agotar o cerrar el ciclo,
  tampoco vuelve a ejecutar el modelo.
- Añadir solamente un filtro no resuelve la ambigüedad pendiente.
- Al quedar una pregunta pendiente, se devuelve el mensaje sin cadenas ni
  programas recomendados prematuramente.

Al agotar el presupuesto, repetir una pregunta o recibir un rechazo, se conserva
el alcance conocido y se devuelve una alternativa temática general, sin atribuir
cobertura a plataformas ni elegir una disciplina por el usuario. Los filtros no
representados se señalan. No se rellenan tres opciones con sentidos inventados.
El cierre anticipado puede ocurrir tras una sola ronda si el modelo propone
volver a preguntar por lo mismo. Dos rondas son un máximo, no una obligación.

Esta entrega conserva las interpretaciones pendientes como hipótesis internas;
no las convierte automáticamente en términos ni hechos editoriales. Separarlas
en cadenas, validar equivalentes y enriquecer la alternativa general con AND,
OR y paréntesis es trabajo de la etapa 7. La alternativa de esta etapa todavía
puede ser solo el tema conservado: no se presenta como la mejora de cadenas
que falta implementar.

Una correspondencia débil con un programa solicitado se explica como límite
del catálogo y no obliga a inventar población o aplicación para justificarla.

## Aislamiento y presentación

El estado es local a la solicitud. El trabajador recupera únicamente el turno
completado anterior de la misma conversación; los errores no sustituyen ese
estado. La caché existente de verificaciones no contiene el contador ni las
preguntas de cada chat. Las conversaciones no alimentan los ejemplos aprobados.

El [componente de respuesta](../../Frontend/src/shared/components/ChatResponseView.jsx)
ya admite mensajes sin búsquedas. No requiere cambios para mostrar una pregunta;
los identificadores y contadores privados no se exponen en el historial público.

## Implementación y pruebas

- [Estado y contratos](../../Agent/src/biblioteca_agent/contracts.py).
- [Transiciones y conservación](../../Agent/src/biblioteca_agent/dialogue.py).
- [Orquestación y límite centralizado](../../Agent/src/biblioteca_agent/runtime.py).
- [Instrucciones del intérprete](../../Agent/resources/prompts/intent_classifier.md).
- [Conversaciones de aceptación controladas](../../Agent/tests/test_clarification.py).
- [Transporte y aislamiento en el Backend](../apps/agent/tests/test_chat.py).

Las pruebas controladas comprueban el límite, las transiciones, restricciones,
reinicio, cambios de catálogo, aislamiento concurrente y preguntas tardías.
No miden por sí solas la calidad de interpretación del modelo real.

Durante la primera comprobación real, Qwen omitió la ambigüedad inicial y
pasó a verificar disciplinas. Se corrigió la llamada para exigir
`requiere_aclaracion`, `aclaracion` y `aspecto_aclaracion`, además de comprobar
que la respuesta realmente incluya esos campos. Se reforzó el criterio con
un ejemplo contrastado de consulta ambigua y consulta concreta. La primera
comprobación se interrumpió; no cuenta como una aceptación correcta.

Resultados del host (2026-12-04):

| Comprobación | Resultado |
| --- | --- |
| Suite completa del agente | 191 pruebas correctas, 286,243 s; incluye contratos y transporte del clasificador. |
| Conversaciones y regresiones tras afinar el cierre y la concreción | 42 pruebas correctas, 1,340 s; incluyen respuesta parcial y reinicio de consulta autónoma con operación automática. |
| Pruebas del chat del Backend | 18 correctas, 1,077 s; estado completo, aislamiento entre chats, errores y privacidad del historial. |
| Imagen final, sin montar fuentes | 20 comprobaciones correctas, 1,519 s, de aclaraciones y transporte. |
| API autenticada de la imagen final, sin red ni mocks | Correcta: estado con dos rondas y respuesta de desconocimiento; conserva búsqueda, cierra el ciclo, ofrece orientación general y registra cero inferencias. 2,634 s. |
| Compose, sintaxis, diagnósticos y diferencias de Git | Sin errores. |

Los recuentos se solapan y no deben sumarse como casos independientes. La suite
completa se ejecutó antes de la última regresión, cubierta después por las
comprobaciones focalizadas y por la imagen final.

La conversación final con Qwen3-4B-Instruct-2507 pasó las aserciones funcionales
de sus tres turnos, con catálogo controlado y sin ejemplos RAG:

| Turno | Comportamiento observado | Inferencias | Tiempo |
| --- | --- | --- | --- |
| «Quiero investigar modelos» | Una pregunta temprana, sin cadenas ni verificación disciplinar. | 1 | 497,34 s |
| «Me interesan modelos para analizar sistemas» | Propuso una pregunta repetida; el servidor la bloqueó y cerró con orientación general. Conservó el identificador y el contador en uno. | 1 | 181,51 s |
| «Todavía no tengo claro el tipo de sistema» | Conservó el tema y el ciclo cerrado, sin otra pregunta. | 0 | 1,14 s |

Una comprobación anterior había mostrado un bloqueo excesivo por aspecto:
una respuesta parcial puede justificar otra pregunta más concreta sobre ese
mismo aspecto. El control final distingue el progreso del tema de una
repetición; una regresión positiva confirma que se permite esa segunda pregunta.
En la conversación real final el modelo volvió a proponer una pregunta
repetida y se rechazó. No se forzó una segunda ronda para rellenar el máximo.
El límite de dos se comprueba además con conversaciones controladas y con
una solicitud real a la API final que ya contiene dos rondas, sin red ni mocks.

Esto confirma los controles y el aislamiento, no que Qwen elija siempre la
mejor pregunta de seguimiento. Las latencias incluyen prefill y reutilización
parcial de contexto; no son un promedio de todas las consultas. La primera
repetición anterior tardó 603,41 / 233,01 / 233,31 s y todavía ejecutaba el modelo
en el tercer turno; el cierre determinista final evita ese cálculo innecesario.

El proceso final no pudo guardar su archivo auxiliar de métricas por permisos
del volumen de pruebas, después de superar las tres aserciones funcionales.
Los valores anteriores se registraron desde su salida; no se repitieron las
inferencias ni se reconstruyeron respuestas para ocultar ese fallo de registro.

No se migró ni alimentó la base activa. La API se probó en contenedores
temporales con catálogo controlado y pesos locales. Para aplicar los cambios:

```bash
docker compose up -d --build
```

La etapa 7 continúa pendiente: equivalentes seguros, supuestos y planificación
de cadenas; esta etapa no acredita una mejora semántica de las cadenas finales.
