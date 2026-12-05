# Etapa 7: equivalentes conservadores y planificación de cadenas

Fecha: 2026-12-04. Implementación y verificación funcional; la evaluación
integral de calidad con más conversaciones corresponde a la etapa 8.

## Decisiones confirmadas

El responsable aceptó variantes seguras y un vocabulario explícito revisable,
separado del RAG. Una propuesta nueva sin respaldo conserva el término original.
No se usa la cercanía E5 como prueba de equivalencia ni se pide al usuario que
elija sinónimos. También confirmó mantener en borrador las 149 revistas cuyos
enlaces registrados no están disponibles; queda cerrada la fase intermedia.

## Cambios

El [planificador](../../Agent/src/biblioteca_agent/query_planning.py) conserva
un tema y grupos de conceptos originales antes de representar una consulta
para cada plataforma. Sigue usando los controles extractivos existentes para
impedir que los conceptos del clasificador omitan modificadores o introduzcan
palabras ajenas. El Backend conserva la autoridad sobre programas, áreas,
revistas, plataformas y capacidades; este paso no crea relaciones editoriales.

El [vocabulario inicial](../../Agent/resources/search/equivalents-v1.json)
contiene 16 familias en español, inglés y portugués. Cada una identifica el
idioma, los términos y la razón de equivalencia. Incluye variantes gramaticales
y paráfrasis concretas; no contiene IDs, revistas, plataformas ni respaldo de
temas. Por ejemplo, fermentación microbiana admite fermentación por
microorganismos, pero no fermentación bacteriana, una especie ni un sustrato.
Bioplásticos no admite plásticos biodegradables como equivalente automático.

El clasificador puede devolver `equivalentes_propuestos` con `original` y
`equivalente`, dentro de la llamada existente. La propuesta necesita un original
literal y pertenecer a la misma familia revisada en el idioma del usuario.
No se aceptan puntuaciones de confianza generadas por el propio modelo. Las
propuestas auxiliares mal formadas se descartan sin repetir una clasificación
válida. El vocabulario también permite variantes seguras aunque el modelo no
proponga ninguna. No se agrega una nueva llamada de inferencia ni una consulta
E5 para validar cada palabra.

El análisis privado registra los grupos originales, variantes, familias y
propuestas semánticas descartadas. No se obtienen equivalentes de títulos ni de
ejemplos RAG. La traducción contextual de títulos pertinentes sigue permitida
por las reglas, pero esta etapa no introduce un traductor de títulos.

## Representación y límites

| Situación | Comportamiento |
| --- | --- |
| AND, OR y paréntesis declarados | OR dentro del grupo de alternativas y AND entre los conceptos necesarios. |
| Sin OR o sin agrupación | Consultas simples separadas, manteniendo el contexto común y hasta tres por plataforma. |
| Sin AND declarado | Se conservan los conceptos como texto y se informa que no se garantiza su intersección. |
| Alternativas originales | Tienen prioridad sobre variantes opcionales; no se eliminan para completar un cupo de sinónimos. |
| Más de tres combinaciones originales sin agrupación | Se conserva el tema completo y se advierte el límite, sin truncar silenciosamente el alcance. |
| Negación temática | Se conserva la frase completa; no se convierte en NOT ni se vuelve una opción OR. |
| Alcance disyuntivo ambiguo | Se conserva el texto y se informa que no se puede decidir su precedencia. |
| Término desconocido o propuesta dudosa | Original sin expansión. No se inventan equivalentes para forzar OR. |
| Cobertura insuficiente | Cadena general sin plataforma, sin campos ni filtros inventados y sin afirmar respaldo editorial. |
| Cobertura general o parcial | Se añade una orientación general junto a las plataformas que realmente tengan respaldo disciplinar. |
| Aclaraciones cerradas | Hasta tres interpretaciones condicionales separadas que conserven todas las palabras de contenido ya conocidas; si no pasan ese control, una consulta general del tema original. |

Los filtros registrados se aplican a cada variante solo cuando la plantilla,
los operadores y la agrupación declarados permiten representarlos. Se mantienen
los filtros no aplicados. Las alternativas generales no prometen compatibilidad
universal con buscadores ni resultados comprobados.

El [contrato del agente](../../Agent/src/biblioteca_agent/contracts.py) y el
[serializador del Backend](../apps/agent/chat_serializers.py) impiden más de
tres cadenas por ID de plataforma, contando también las alternativas generales
con ID nulo. No cambian los campos públicos ni el estado de conversaciones. El
Frontend ya itera la lista de búsquedas con claves que incluyen su índice:
admite varias cadenas para el mismo recurso y oculta el enlace para orientación
general, por lo que no requiere cambios de formato.

## Mantenimiento del vocabulario

1. Editar el JSON versionado con términos del mismo idioma y significado,
   indicando una razón concreta. No introducir un subtipo, técnica, especie,
   método, población o propósito como equivalente de una categoría más amplia.
2. Añadir un caso positivo y negativos relevantes en las
   [pruebas del planificador](../../Agent/tests/test_query_planning.py).
3. Revisar el cambio y reconstruir/recrear la API. La lectura del vocabulario
   se guarda en memoria por proceso; no es un editor administrativo ni se
   alimenta automáticamente de conversaciones o del RAG.

Cambiar este vocabulario no requiere migrar la base ni recalcular los embeddings
RAG. No cambia aprobaciones ni convierte sus ejemplos en conocimiento editorial.

## Verificación

- Suite completa final del agente: 219 pruebas aprobadas en 227,291 s, con
  equivalencia, idioma, alcance booleano, negaciones, filtros, aislamiento y
  propuestas auxiliares mal formadas. No requiere red ni pesos generativos.
- Backend: 6 pruebas aprobadas de contrato y cliente; tres alternativas válidas
  se aceptan y cuatro por la misma plataforma se rechazan, incluso con nombres
  distintos o ID nulo.
- Regresiones enfocadas tras añadir orientación para cobertura parcial:
  114 pruebas aprobadas de aclaración, clasificación, filtros y construcción.
- Guardas finales y prioridad léxica: 27 pruebas enfocadas aprobadas. Un
  clasificador que separe fermentación y microbiana no descompone esa familia
  revisada en dos términos independientes.
- Imágenes del Compose principal reconstruidas. Las 27 pruebas enfocadas
  también pasan sin montar el código fuente; la imagen final reproduce las
  tres variantes reales de DOAJ y representa el mismo tema con agrupación en
  la cadena general. El contrato del Backend se comprobó desde su imagen.
- Prueba real: cliente Backend → RAG E5 → API → Qwen3-4B-Instruct-2507
  Q4_K_M en CPU, con PostgreSQL, 1.498 revistas publicadas y 71 ejemplos
  aprobados e indexados. La consulta de producción de bioplásticos mediante
  fermentación microbiana devuelve DOAJ, con 195 revistas del programa
  Ingeniería Biotecnológica como respaldo disciplinar, sin afirmar artículos
  específicos. La clasificación y la verificación disciplinar fueron reales.
- DOAJ declara AND/OR y **no** declara paréntesis: corresponde generar tres
  cadenas simples, no imponer una expresión agrupada. La primera comprobación
  del arnés exigía OR en cada cadena y falló por esa expectativa equivocada;
  el agente había respondido. Se corrigió la comprobación de capacidades.
- Se ejecutaron dos seguimientos reales, «Solo en español» y «Solo en inglés»,
  que devolvieron estado ok, tres variantes, cero inferencias y verificación
  disciplinar reutilizada. Tiempos del cliente: 4,19 s y 4,23 s. El primer
  seguimiento usó un estado reconstruido del contexto inicial conocido,
  porque el arnés original terminó sin guardar la respuesta completa; el
  segundo usó el estado realmente devuelto por la API. Por tanto, esta prueba
  no demuestra por sí sola la continuidad del UUID original de la primera
  respuesta, cubierta por las pruebas controladas y pendiente de una revisión
  integral en la etapa 8.

Ejemplo real del seguimiento en español, respetando las plantillas declaradas:

```text
produccion de bioplasticos AND fermentacion microbiana AND index.language:es
produccion de bioplastico AND fermentacion microbiana AND index.language:es
produccion de bioplasticos AND fermentacion por microorganismos AND index.language:es
```

La consulta general para el mismo tema permite agrupación convencional y OR,
pero no presenta esa sintaxis como compatible con DOAJ. El cambio a publicaciones
en inglés conserva los términos temáticos en español y cambia únicamente el
filtro registrado a `index.language:en`.

Los registros de llama.cpp para la consulta inicial suman 695,746 s de
clasificación y 775,605 s de verificación: aproximadamente 24,5 minutos de
inferencia en este host. Es una medición funcional de dos llamadas con parte
de la suite ejecutándose en paralelo, no un benchmark ni una media de consultas.
El planificador no añade una tercera llamada generativa. No se repitieron esas
dos inferencias tras corregir la expectativa errónea del arnés.

Las pruebas controladas evalúan alcance y rechazos concretos, no una garantía de
acierto del generador ante cualquier consulta. La cobertura lingüística inicial
es limitada deliberadamente: los términos no contemplados conservan su forma
original. No se modifican los pesos de Qwen ni se consulta Internet desde el
agente. La revisión semántica extensa y las mediciones comparativas continúan
en la etapa 8.
