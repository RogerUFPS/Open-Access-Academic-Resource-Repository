# Dataset de prompts y casos de evaluación

## Objetivo y alcance

Dataset `agent-search-quality-es`, versión `1.0.0`, compuesto por los 30 prompts
y cadenas de referencia aportados por el responsable del producto. Conserva su
orden original mediante IDs estables `CASE-001` a `CASE-030`.

Evalúa la orientación académica, la conservación de la necesidad y la calidad
de `busquedas[].cadena` del agente actual. No es material para alimentar el RAG
ni autoriza incorporar sus términos al vocabulario de producción. No cargar los
casos en el RAG ni incluir sus cadenas esperadas en el contexto del modelo al evaluarlo.

Este documento define casos, no registra una ejecución ni afirma que el agente
ya produzca estas respuestas. No se han verificado en esta preparación las
relaciones vigentes del Backend para los 30 temas.

## Estructura adaptada al agente actual

El contrato vigente está en [contracts.py](../../Agent/src/biblioteca_agent/contracts.py)
y [chat_serializers.py](../../Backend/apps/agent/chat_serializers.py). El
[contrato de diseño](11_CONTRATO_SALIDA.md) es una propuesta; no describe
necesariamente los campos que devuelve hoy el servicio.

| Campo del caso | Uso |
| --- | --- |
| `case_id` | Identificador estable, independiente del orden de ejecución. |
| `category` | Tema directo, interdisciplinario o multilingüe; no afirma cobertura del catálogo. |
| `user_prompt` | Necesidad exacta: se envía como `prompt`, sin anteponer «Necesidad:» ni añadir términos de la referencia. |
| `required_concepts` | Aspectos expresados por el usuario que debe conservar la estrategia. |
| `expected_query` | Cadena íntegra aportada; referencia temática general, no consulta validada para una plataforma concreta. |
| `reference_caveats` | Restricciones añadidas, expansiones no equivalentes o diferencias entre prompt y referencia. No se envían al modelo. |

Los metadatos `defaults` del bloque JSON se aplican a todos los casos; los
campos de evaluación no se añaden al DTO de producción. Comprobar la respuesta
pública con sus campos reales:

```text
estado
mensaje
programas_seleccionados[]: id, nombre, puntuacion, razon
busquedas[]: plataforma_id, plataforma, cadena, justificacion
filtros_no_aplicados[]: plataforma_id, plataforma, filtro
```

Al evaluar directamente el agente, iniciar cada caso con `prompt=user_prompt`,
`previous_prompt=""`, `previous_topic=""` y `previous_state=null`. A través del
chat del Backend, crear una conversación independiente por caso. Conservar sus
credenciales fuera de los informes. El Backend aporta los ejemplos RAG y el
contexto según el flujo real; el evaluador no los sustituye por las referencias.

## Reglas comunes y vinculación al catálogo

1. Antes del baseline, fijar un snapshot autorizado del catálogo público, sus
   relaciones, sintaxis y filtros. Registrar digest y versión.
   `backend_snapshot=null` significa pendiente de vinculación, no catálogo vacío.
2. Registrar por caso los IDs y nombres reales de programas, revistas y
   plataformas usados, con evidencia de sus relaciones. Las listas vacías en
   `defaults` no afirman ausencia de cobertura. No inventar IDs ni asignar un
   programa solo por semejanza de nombre.
3. Con relaciones suficientes, evaluar `estado="ok"` y plataformas respaldadas.
   Sin respaldo, admitir orientación general con `plataforma_id=null`,
   `plataforma="generica"` y una limitación explicada; contrastar el estado con
   el contrato y el flujo reales. Falta de cobertura no equivale a fuera de tema.
4. Admitir aclaración si falta información material, máximo dos rondas por
   búsqueda y sin repetir preguntas. Registrar respuesta inicial y estrategia
   final por separado. No inventar respuestas del usuario ni completar su
   intención con términos de `expected_query`.
5. Máximo tres cadenas por plataforma, incluida la orientación general. No
   exigir tres variantes por obligación ni ejecutar los 30 casos en un mismo chat.
6. Comparar semántica, agrupación y restricciones; no exigir igualdad literal,
   orden de términos, mayúsculas o paréntesis redundantes. La coincidencia literal
   por sí sola no demuestra calidad.
7. La orientación general debe combinar AND, OR y paréntesis coherentemente
   cuando corresponda. Para plataformas, adaptar a capacidades configuradas en
   el Backend. No exigir operadores no admitidos; registrar la pérdida de
   expresividad y evaluar el conjunto de hasta tres variantes.
8. Mantener español como idioma de la consulta, salvo siglas y términos
   pertinentes. No confundir el idioma de redacción con el de los documentos.
9. Usar equivalencias seguras y revisables; ante duda conservar el original.
   Un OR de estas referencias no certifica automáticamente sinonimia estricta.
10. No convertir país del tema en país editorial, población en filtro del
    catálogo ni diseño de estudio en tipo de material sin respaldo.
    CASE-004 pide documentos en español **o** portugués: no exigir ambos idiomas
    simultáneamente ni tratarlos solo como palabras temáticas.
11. No imponer restricciones obligatorias ausentes del prompt aunque aparezcan
    en la referencia. Informar por separado fidelidad a la necesidad y cercanía
    a la cadena aportada. Registrar las diferencias señaladas por cada caso.
12. La recomendación no demuestra resultados de artículos ni hallazgos científicos.
    No consultar Internet para decidir relaciones o capacidades del Backend.

## Casos versionados

El siguiente bloque JSON es la colección de esta versión. `expected_query`
conserva íntegramente las cadenas aportadas, incluso frases sin comillas en el
original. Su adaptación sintáctica se evalúa por separado.

```json
{
  "dataset_id": "agent-search-quality-es",
  "version": "1.0.0",
  "source": "Prompts y cadenas aportados por el responsable del producto",
  "case_count": 30,
  "defaults": {
    "language": "es",
    "conversation_mode": "independent",
    "backend_snapshot": null,
    "catalog_binding_status": "pending_snapshot",
    "program_references": [],
    "related_journal_ids": [],
    "platform_references": [],
    "reference_query_scope": "general_not_platform_validated",
    "comparison": "semantic_with_separate_prompt_fidelity",
    "max_queries_per_platform": 3,
    "max_clarification_rounds": 2,
    "load_into_rag": false
  },
  "cases": [
    {
      "case_id": "CASE-001",
      "category": "direct",
      "user_prompt": "Dieta mediterránea y prevención cardiovascular en adultos mayores.",
      "required_concepts": [
        "dieta mediterránea",
        "prevención cardiovascular",
        "adultos mayores"
      ],
      "expected_query": "(\"dieta mediterránea\" OR \"patrón dietético mediterráneo\") AND (\"enfermedad cardiovascular\" OR \"enfermedades cardiovasculares\" OR \"cardiopatía\") AND (\"adultos mayores\" OR \"personas mayores\" OR \"ancianos\") AND (prevención OR riesgo) AND (\"revisión sistemática\" OR \"metaanálisis\")",
      "reference_caveats": [
        "El prompt no exige revisión sistemática ni metaanálisis; no imponerlos como filtros obligatorios. Riesgo no sustituye por sí solo prevención."
      ]
    },
    {
      "case_id": "CASE-002",
      "category": "interdisciplinary",
      "user_prompt": "Inteligencia artificial en diagnóstico por imagen de cáncer de mama.",
      "required_concepts": [
        "inteligencia artificial",
        "diagnóstico por imagen",
        "cáncer de mama"
      ],
      "expected_query": "(\"inteligencia artificial\" OR \"aprendizaje profundo\" OR \"aprendizaje automático\") AND (\"cáncer de mama\" OR \"neoplasia de mama\") AND (diagnóstico OR \"diagnóstico por imagen\" OR mamografía) AND (ensayo OR \"ensayo clínico\")",
      "reference_caveats": [
        "Ensayo clínico no está solicitado. Mamografía es una modalidad de imagen; aprendizaje profundo y automático son enfoques de IA, no equivalencias completas."
      ]
    },
    {
      "case_id": "CASE-003",
      "category": "interdisciplinary",
      "user_prompt": "Determinantes sociales de la salud mental en adolescentes latinoamericanos.",
      "required_concepts": [
        "determinantes sociales",
        "salud mental",
        "adolescentes",
        "Latinoamérica"
      ],
      "expected_query": "(\"determinantes sociales de la salud\" OR \"factores sociales\" OR socioeconómico) AND (\"salud mental\" OR \"trastorno mental\" OR depresión) AND (adolescente OR adolescentes OR jóvenes) AND (\"América Latina\" OR \"Sudamérica\" OR Brasil OR México)",
      "reference_caveats": [
        "Brasil y México son ejemplos, no equivalencias de toda Latinoamérica. Depresión es un enfoque específico; jóvenes es más amplio que adolescentes."
      ]
    },
    {
      "case_id": "CASE-004",
      "category": "multilingual",
      "user_prompt": "COVID-19 y atención primaria en Brasil, en español o portugués.",
      "required_concepts": [
        "COVID-19",
        "atención primaria",
        "Brasil",
        "documentos en español o portugués"
      ],
      "expected_query": "(\"COVID-19\" OR \"pandemia\") AND (\"atención primaria de salud\" OR \"atención primaria\") AND (Brasil) AND (español OR portugués)",
      "reference_caveats": [
        "Pandemia aislada puede recuperar otras pandemias. Los idiomas son alternativas de los documentos, no solo términos temáticos; aplicar mecanismos soportados o declarar filtros_no_aplicados. Brasil no implica país editorial."
      ]
    },
    {
      "case_id": "CASE-005",
      "category": "direct",
      "user_prompt": "Resistencia antimicrobiana en infecciones hospitalarias.",
      "required_concepts": [
        "resistencia antimicrobiana",
        "infecciones hospitalarias"
      ],
      "expected_query": "(\"resistencia antimicrobiana\" OR \"resistencia a antibióticos\") AND (\"infección nosocomial\" OR \"infección hospitalaria\" OR \"infección asociada a la atención sanitaria\")",
      "reference_caveats": [
        "Antibióticos es más específico que antimicrobianos y la atención sanitaria puede abarcar ámbitos no hospitalarios."
      ]
    },
    {
      "case_id": "CASE-006",
      "category": "interdisciplinary",
      "user_prompt": "Control de drones autónomos en entornos urbanos.",
      "required_concepts": [
        "drones autónomos",
        "control",
        "entornos urbanos"
      ],
      "expected_query": "(\"dron autónomo\" OR \"drones autónomos\" OR \"vehículo aéreo no tripulado\" OR \"vehículos aéreos no tripulados\") AND (\"algoritmo de control\" OR \"algoritmos de control\" OR \"sistema de control\") AND (\"entorno urbano\" OR \"entornos urbanos\" OR \"zona urbana\")",
      "reference_caveats": [
        "No todo vehículo no tripulado es autónomo; conservar autonomía y ámbito urbano."
      ]
    },
    {
      "case_id": "CASE-007",
      "category": "interdisciplinary",
      "user_prompt": "Eficiencia energética en centros de datos con refrigeración líquida.",
      "required_concepts": [
        "eficiencia energética",
        "centros de datos",
        "refrigeración líquida"
      ],
      "expected_query": "(\"centro de datos\" OR \"centros de datos\") AND (\"eficiencia energética\" OR \"consumo energético\" OR \"consumo de energía\") AND (\"refrigeración líquida\" OR \"refrigeración por inmersión\" OR \"refrigeración directa al chip\")",
      "reference_caveats": [
        "Inmersión y refrigeración directa al chip son enfoques; no hacer obligatorio uno de ellos ni sustituir refrigeración líquida por refrigeración genérica."
      ]
    },
    {
      "case_id": "CASE-008",
      "category": "direct",
      "user_prompt": "Baterías de estado sólido con alta conductividad iónica.",
      "required_concepts": [
        "baterías de estado sólido",
        "alta conductividad iónica"
      ],
      "expected_query": "(\"batería de estado sólido\" OR \"baterías de estado sólido\" OR \"batería totalmente sólida\") AND (\"electrolito sólido\" OR \"electrolitos sólidos\" OR \"conductividad iónica\") AND (\"alta conductividad\" OR \"conductor iónico rápido\" OR \"conductores iónicos rápidos\")",
      "reference_caveats": [
        "Electrolito sólido es un componente relacionado, no sinónimo de conductividad iónica. No ampliar a conductividad eléctrica genérica."
      ]
    },
    {
      "case_id": "CASE-009",
      "category": "interdisciplinary",
      "user_prompt": "Gemelos digitales en fabricación inteligente e Industria 4.0.",
      "required_concepts": [
        "gemelos digitales",
        "fabricación inteligente",
        "Industria 4.0"
      ],
      "expected_query": "(\"gemelo digital\" OR \"gemelos digitales\") AND (\"fabricación inteligente\" OR \"industria 4.0\" OR \"internet industrial de las cosas\")",
      "reference_caveats": [
        "Internet industrial de las cosas es una expansión relacionada; conservar el contexto de fabricación."
      ]
    },
    {
      "case_id": "CASE-010",
      "category": "direct",
      "user_prompt": "Análisis de ciclo de vida de paneles solares fotovoltaicos.",
      "required_concepts": [
        "análisis de ciclo de vida",
        "paneles solares fotovoltaicos"
      ],
      "expected_query": "(\"análisis de ciclo de vida\" OR \"evaluación de ciclo de vida\") AND (\"panel solar\" OR \"paneles solares\" OR \"fotovoltaico\" OR \"fotovoltaica\")",
      "reference_caveats": [
        "No sustituir análisis de ciclo de vida por rendimiento o eficiencia del panel."
      ]
    },
    {
      "case_id": "CASE-011",
      "category": "interdisciplinary",
      "user_prompt": "Redes sociales y polarización política en jóvenes.",
      "required_concepts": [
        "redes sociales",
        "polarización política",
        "jóvenes"
      ],
      "expected_query": "(\"redes sociales\" OR \"medios sociales\") AND (\"polarización política\" OR \"polarización\") AND (juventud OR \"jóvenes\" OR adolescentes)",
      "reference_caveats": [
        "Adolescentes es una población más acotada; polarización aislada no debe desplazar el sentido político."
      ]
    },
    {
      "case_id": "CASE-012",
      "category": "direct",
      "user_prompt": "Memoria histórica y posconflicto en Colombia.",
      "required_concepts": [
        "memoria histórica",
        "posconflicto",
        "Colombia"
      ],
      "expected_query": "(\"memoria histórica\") AND (posconflicto OR \"postconflicto\" OR \"post-conflicto\") AND (Colombia)",
      "reference_caveats": [
        "Colombia es el ámbito temático, no necesariamente el país de edición de la revista."
      ]
    },
    {
      "case_id": "CASE-013",
      "category": "direct",
      "user_prompt": "Representación de la mujer en la literatura latinoamericana del siglo XX.",
      "required_concepts": [
        "representación de la mujer",
        "literatura latinoamericana",
        "siglo XX"
      ],
      "expected_query": "(\"representación de la mujer\" OR \"representación femenina\") AND (\"literatura latinoamericana\") AND (\"siglo XX\")",
      "reference_caveats": [
        "Siglo XX delimita el objeto de estudio, no necesariamente la fecha de publicación del artículo o la revista."
      ]
    },
    {
      "case_id": "CASE-014",
      "category": "interdisciplinary",
      "user_prompt": "Gentrificación y cohesión social en barrios históricos.",
      "required_concepts": [
        "gentrificación",
        "cohesión social",
        "barrios históricos"
      ],
      "expected_query": "(gentrificación AND (\"cohesión social\" OR comunidad OR \"capital social\") AND (\"barrio histórico\" OR \"barrios históricos\" OR \"centro histórico\"))",
      "reference_caveats": [
        "Comunidad y capital social son conceptos relacionados, no equivalencias exactas de cohesión social."
      ]
    },
    {
      "case_id": "CASE-015",
      "category": "interdisciplinary",
      "user_prompt": "Ética de la inteligencia artificial desde la filosofía.",
      "required_concepts": [
        "ética",
        "inteligencia artificial",
        "enfoque filosófico"
      ],
      "expected_query": "(ética OR ético) AND (\"inteligencia artificial\")",
      "reference_caveats": [
        "La referencia no explicita filosofía: comprobar que la orientación conserve ese enfoque y no se limite a implementación técnica."
      ]
    },
    {
      "case_id": "CASE-016",
      "category": "interdisciplinary",
      "user_prompt": "Inversión extranjera directa y emprendimiento local en economías emergentes.",
      "required_concepts": [
        "inversión extranjera directa",
        "emprendimiento local",
        "economías emergentes"
      ],
      "expected_query": "(\"inversión extranjera directa\" OR \"IED\") AND (emprendimiento OR \"nueva empresa\" OR \"nuevas empresas\" OR startup) AND (\"economía emergente\" OR \"economías emergentes\" OR \"país en desarrollo\" OR \"países en desarrollo\")",
      "reference_caveats": [
        "La referencia no explicita local; conservarlo en la estrategia. País en desarrollo y economía emergente no son categorías idénticas."
      ]
    },
    {
      "case_id": "CASE-017",
      "category": "direct",
      "user_prompt": "Diversidad de género en consejos y rendimiento financiero.",
      "required_concepts": [
        "diversidad de género en consejos",
        "rendimiento financiero"
      ],
      "expected_query": "(\"diversidad de género en el consejo\" OR \"mujeres en los consejos\" OR \"consejeras\") AND (\"rendimiento financiero\" OR \"resultado financiero\" OR \"rentabilidad\")",
      "reference_caveats": [
        "La referencia interpreta consejos como órganos de gobierno corporativo. Registrar una aclaración si es material precisar ese sentido; no confundir consejos con recomendaciones."
      ]
    },
    {
      "case_id": "CASE-018",
      "category": "direct",
      "user_prompt": "Comportamiento del consumidor y confianza en el comercio electrónico.",
      "required_concepts": [
        "comportamiento del consumidor",
        "confianza",
        "comercio electrónico"
      ],
      "expected_query": "(\"comportamiento del consumidor\") AND (\"comercio electrónico\" OR \"compra en línea\" OR \"compras en línea\") AND (confianza OR \"confianza en línea\")",
      "reference_caveats": [
        "No reducir confianza a seguridad informática ni omitir el comportamiento del consumidor."
      ]
    },
    {
      "case_id": "CASE-019",
      "category": "interdisciplinary",
      "user_prompt": "Finanzas descentralizadas e inclusión financiera.",
      "required_concepts": [
        "finanzas descentralizadas",
        "inclusión financiera"
      ],
      "expected_query": "(\"finanzas descentralizadas\" OR DeFi) AND (\"inclusión financiera\" OR \"personas no bancarizadas\" OR \"acceso financiero\")",
      "reference_caveats": [
        "Personas no bancarizadas es una población relacionada; no sustituir el tema por criptomonedas o especulación en general."
      ]
    },
    {
      "case_id": "CASE-020",
      "category": "direct",
      "user_prompt": "Marketing digital en pymes con estudio de caso.",
      "required_concepts": [
        "marketing digital",
        "pymes",
        "estudio de caso"
      ],
      "expected_query": "(\"marketing digital\") AND (\"pymes\" OR \"pequeñas y medianas empresas\") AND (\"estudio de caso\" OR \"estudios de caso\")",
      "reference_caveats": [
        "Aquí el diseño de estudio sí está solicitado. No omitirlo ni convertirlo en un filtro no respaldado por el Backend."
      ]
    },
    {
      "case_id": "CASE-021",
      "category": "interdisciplinary",
      "user_prompt": "Cambio climático y biodiversidad en arrecifes de coral.",
      "required_concepts": [
        "cambio climático",
        "biodiversidad",
        "arrecifes de coral"
      ],
      "expected_query": "(\"cambio climático\" OR \"calentamiento oceánico\" OR acidificación) AND (\"arrecife de coral\" OR \"arrecifes de coral\" OR \"blanqueamiento de coral\") AND (biodiversidad OR \"salud del ecosistema\" OR resiliencia)",
      "reference_caveats": [
        "Calentamiento, acidificación, blanqueamiento y resiliencia son expansiones relacionadas, no equivalencias individuales de los tres conceptos principales."
      ]
    },
    {
      "case_id": "CASE-022",
      "category": "interdisciplinary",
      "user_prompt": "Remediación de suelos con metales pesados mediante plantas hiperacumuladoras.",
      "required_concepts": [
        "remediación de suelos",
        "metales pesados",
        "plantas hiperacumuladoras"
      ],
      "expected_query": "(\"remediación de suelos\" OR fitorremediación) AND (\"metales pesados\" OR \"elementos traza\") AND (hiperacumuladora OR hiperacumuladoras OR \"planta hiperacumuladora\" OR \"plantas hiperacumuladoras\")",
      "reference_caveats": [
        "Elementos traza es más amplio; mantener el suelo como medio y las plantas hiperacumuladoras como método."
      ]
    },
    {
      "case_id": "CASE-023",
      "category": "direct",
      "user_prompt": "Conservación de la Amazonía y servicios ecosistémicos.",
      "required_concepts": [
        "conservación",
        "Amazonía",
        "servicios ecosistémicos"
      ],
      "expected_query": "(Amazonía AND conservación) AND (\"servicios ecosistémicos\" OR \"servicios del ecosistema\")",
      "reference_caveats": [
        "No sustituir Amazonía por un único país ni eliminar la delimitación territorial."
      ]
    },
    {
      "case_id": "CASE-024",
      "category": "direct",
      "user_prompt": "Microplásticos como vectores de contaminantes en agua dulce.",
      "required_concepts": [
        "microplásticos",
        "transporte de contaminantes como vectores",
        "agua dulce"
      ],
      "expected_query": "(microplásticos OR microplástico) AND (agua dulce OR río OR ríos OR lago OR lagos) AND (contaminante OR contaminantes OR vector OR vectores)",
      "reference_caveats": [
        "Agua dulce se conserva sin comillas como en el original; adaptar su tratamiento al destino. Contaminantes OR vectores no garantiza la relación de transporte: evaluarla y evitar contaminación marina."
      ]
    },
    {
      "case_id": "CASE-025",
      "category": "direct",
      "user_prompt": "Agricultura regenerativa y salud del suelo.",
      "required_concepts": [
        "agricultura regenerativa",
        "salud del suelo"
      ],
      "expected_query": "(\"agricultura regenerativa\") AND (\"salud del suelo\" OR \"calidad del suelo\" OR \"fertilidad del suelo\")",
      "reference_caveats": [
        "Fertilidad es una dimensión de salud del suelo; no sustituir agricultura regenerativa por agricultura genérica."
      ]
    },
    {
      "case_id": "CASE-026",
      "category": "direct",
      "user_prompt": "Superconductores de alta temperatura.",
      "required_concepts": [
        "superconductores de alta temperatura"
      ],
      "expected_query": "(\"superconductor de alta temperatura\" OR \"superconductores de alta temperatura\" OR cupratos) AND (\"temperatura crítica\" OR \"propiedades superconductoras\" OR \"diseño de materiales\")",
      "reference_caveats": [
        "Temperatura crítica, propiedades y diseño son enfoques de la referencia no exigidos por el prompt. Cupratos no abarca todos estos superconductores. Admitir aclaración del enfoque si es necesaria."
      ]
    },
    {
      "case_id": "CASE-027",
      "category": "direct",
      "user_prompt": "Materia oscura y física de partículas.",
      "required_concepts": [
        "materia oscura",
        "física de partículas"
      ],
      "expected_query": "(\"materia oscura\") AND (detección OR \"detección directa\" OR \"detección indirecta\") AND (\"física de partículas\" OR \"partículas masivas débilmente interactuantes\" OR WIMP)",
      "reference_caveats": [
        "Detección y WIMP son enfoques añadidos por la referencia; no limitar obligatoriamente la búsqueda a detección o a un candidato de partícula."
      ]
    },
    {
      "case_id": "CASE-028",
      "category": "interdisciplinary",
      "user_prompt": "Plegamiento de proteínas y enfermedades neurodegenerativas.",
      "required_concepts": [
        "plegamiento de proteínas",
        "enfermedades neurodegenerativas"
      ],
      "expected_query": "(\"plegamiento de proteínas\" OR \"mal plegamiento de proteínas\") AND (\"enfermedad neurodegenerativa\" OR \"enfermedades neurodegenerativas\" OR Alzheimer OR Parkinson) AND (mecanismo OR mecanismos OR agregación)",
      "reference_caveats": [
        "Alzheimer y Parkinson son ejemplos, no equivalencias de todas las enfermedades neurodegenerativas. Mecanismos y agregación son enfoques añadidos, no restricciones obligatorias del prompt."
      ]
    },
    {
      "case_id": "CASE-029",
      "category": "interdisciplinary",
      "user_prompt": "Realidad aumentada en arte interactivo.",
      "required_concepts": [
        "realidad aumentada",
        "arte interactivo"
      ],
      "expected_query": "(\"realidad aumentada\") AND (\"arte interactivo\" OR \"arte mediático\" OR \"arte digital\")",
      "reference_caveats": [
        "Arte digital o mediático no implica interacción; conservarla y no sustituir realidad aumentada por realidad virtual."
      ]
    },
    {
      "case_id": "CASE-030",
      "category": "interdisciplinary",
      "user_prompt": "Diseño centrado en el usuario en videojuegos educativos.",
      "required_concepts": [
        "diseño centrado en el usuario",
        "videojuegos educativos"
      ],
      "expected_query": "(\"diseño centrado en el usuario\" OR \"diseño centrado en las personas\" OR \"diseño participativo\") AND (\"juego educativo\" OR \"juegos educativos\" OR \"juego serio\" OR \"juegos serios\" OR \"aprendizaje basado en juegos\")",
      "reference_caveats": [
        "Diseño participativo, juegos serios y aprendizaje basado en juegos son enfoques relacionados; conservar el carácter de videojuego educativo y el diseño centrado en el usuario."
      ]
    }
  ]
}
```

## Registro y comparación de ejecuciones

Guardar por ejecución:

- versión del dataset, IDs ejecutados y subconjuntos omitidos;
- versión de código, prompt del sistema, configuración y modelo GGUF exacto;
- modo de inferencia (`stub`, `replay`, `fast_model` o `local_qwen`), sin
  equiparar simulación con validación de calidad del modelo local;
- snapshot/digest del catálogo, sintaxis, filtros y versiones de embeddings/RAG;
- petición efectiva, salida cruda, salida parseada y estado de la conversación;
- programas/plataformas y relaciones utilizadas, ejemplos RAG recuperados;
- referencia original, cadenas obtenidas y diferencias semánticas/sintácticas;
- fidelidad al prompt, expansiones justificadas, restricciones y limitaciones;
- aclaraciones, respuestas reales del usuario, latencia, errores y puntuación
  según la [guía del evaluador](08_AGENTE_EVALUADOR.md).

Comparar versiones con el mismo snapshot. Vincular las referencias de cada caso
al catálogo y conservarlas en el manifiesto antes de comparar variantes. Si cambia
el catálogo o se corrige un prompt/referencia, versionar y repetir el baseline;
no ajustar el dataset para favorecer una implementación.

Los 30 casos son necesidades académicas, no afirmaciones de cobertura institucional.
Esta versión no añade conversaciones de seguimiento, rechazo fuera de dominio
ni fixtures explícitos de catálogo vacío. Esas regresiones requieren casos
adicionales; no declarar cubierta su conducta por inferencia. La muestra rápida
de cinco casos y la aceptación completa de treinta están definidas en
[02_FLUJO_ORQUESTACION.md](02_FLUJO_ORQUESTACION.md). Una evaluación parcial
debe declarar sus IDs y no emitir aceptación global del dataset completo.
