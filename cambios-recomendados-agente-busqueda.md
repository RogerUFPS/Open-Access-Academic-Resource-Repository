# Cambios recomendados para mejorar las cadenas de búsqueda del agente

Basado en `flujo-actual-del-agente.md` y `respuestas-modal.md` (79 casos, 119 cadenas, Qwen3-4B-Instruct-2507).

---

## 1. Resumen ejecutivo

**El problema no es principalmente el modelo, es el diseño.** Hoy el LLM solo clasifica la intención y elige entre opciones ya construidas. La cadena la arma código a partir de bloques literales del prompt, y un término solo entra si está en una lista revisada (`equivalents-v1.json`) o en una coincidencia inequívoca del tesauro UNESCO. Todo lo que el modelo "sabe" y podría aportar (sinónimos, siglas, traducciones, términos más específicos) se descarta antes de llegar al usuario.

**Cambio de filosofía propuesto:**

| Hoy | Propuesto |
| --- | --- |
| Confianza = término *comprobado* en una lista | Confianza = la cadena *funciona* al ejecutarla y pasa guardas de forma y deriva |
| El modelo clasifica; el código escribe la cadena | El modelo diseña un mapa de conceptos con libertad; el código valida y renderiza |
| Un término no respaldado se omite | Un término no respaldado se incluye, se etiqueta por origen y se somete a guardas |
| La cadena depende de que el catálogo cubra el tema | La cadena siempre se genera; la plataforma es un añadido opcional |
| Se evalúa por número de términos | Se evalúa por resultados reales en buscadores |

El modelo puede pensar por sí mismo **siempre que el sistema pueda demostrar que los resultados son buenos**. Eso exige dos cosas: guardas automáticas baratas (sección 5) y una evaluación que ejecute las cadenas (sección 9). Sin la segunda, liberar al modelo sería apostar a ciegas.

---

## 2. Qué muestran los datos actuales

Métricas calculadas sobre las 119 cadenas de la corrida:

- **Pobres:** 113 de 119 (95 %) tienen tres bloques o menos; 24 tienen un solo bloque. Solo 1 de 79 casos llega a ≥8 términos.
- **Sin frases exactas:** 0 de 119 usan comillas. `diagnostico por imagen de cancer de mama` sin comillas se interpreta como palabras sueltas o como una frase que casi nadie escribió igual.
- **Casi sin sinónimos:** solo 7 de 119 usan `OR`.
- **Casi sin inglés:** aparece en pocos casos (REV-008, 010, 014, 023, 031, 032, 042, 048, 051) y en ninguno del dataset original. La regla "traducir solo si todos los bloques tienen traducción revisada" lo bloquea casi siempre.
- **Mal formadas:** 12 cadenas con conectores convertidos en operandos (`ia AND y sus efectos AND niños`, `efectos psicologicos AND y sociales y economicos...`), más otras con andamiaje retórico (`para tratar...`, `uso de...`, `influencia de...`, `avances`).
- **Recomendación de plataforma ruidosa:** cáncer de mama con IA → «ingeniería de sistemas»; energía nuclear → «ciencias biológicas»; salud mental → «trabajo social». Todas con puntuación 0.35 y las 68 recomendaciones son DOAJ.
- **Sobre-abstención:** CASE-001, 004 y 027 son temas claros, la cadena es razonable, pero el usuario recibe `informacion_insuficiente` y una advertencia de cobertura.

### Causas raíz identificadas en el flujo

| # | Causa | Sección del flujo |
| --- | --- | --- |
| C1 | Los bloques son fragmentos literales del prompt, no conceptos | 12.3 |
| C2 | Solo se añaden equivalentes de una lista cerrada o del tesauro (si coincide inequívocamente) | 12.4 |
| C3 | Traducción "todo o nada" por bloque | 12.5 |
| C4 | Si el tema propuesto por el modelo "añade o pierde vocabulario", se vuelve al texto literal (esto anula correcciones de typos, siglas y jerga) | 8.4 |
| C5 | No se asume sintaxis de frase exacta ni truncamiento | 11.3 |
| C6 | La cadena está subordinada a que haya cobertura de catálogo; si no la hay, estado degradado | 9, 10.4, 13.6 |
| C7 | El objetivo de "8 expresiones" se persigue con términos respaldados, así que casi nunca se cumple, y como métrica no mide calidad | 13.1 |
| C8 | No hay evaluación con resultados reales | Casos observados |

---

## 3. Arquitectura propuesta

```text
Mensaje del usuario
  → [Existente] Interpretación de intención, filtros, continuidad
  → [NUEVO] Normalización asistida: typos, siglas, jerga, relleno retórico
  → [NUEVO] Mapa de conceptos (LLM, generación libre y estructurada)
  → [NUEVO] Autocrítica (segunda pasada: poda deriva y polisemia)
  → [NUEVO] Guardas deterministas (forma, cobertura, deriva, presupuesto)
  → [CAMBIA] Renderizado en variantes: precisa / amplia / bilingüe
  → [Existente, desacoplado] Plataformas y filtros: añadido opcional
  → Respuesta
```

Principios:

1. **El modelo propone, el código garantiza la forma, la evaluación garantiza la calidad.**
2. **La cadena nunca depende del catálogo.** El catálogo solo decide a qué plataforma apuntar.
3. **Cada término lleva su procedencia** (`usuario`, `modelo`, `vocabulario`), visible internamente y, si conviene, al usuario.
4. **Preferir cadenas separadas por intención** en lugar de una sola cadena que intente ser todo.

---

## 4. El mapa de conceptos (núcleo del cambio)

### 4.1 Esquema propuesto

```json
{
  "idioma_consulta": "es",
  "conceptos": [
    {
      "id": "c1",
      "rol": "objeto | poblacion | contexto | metodo | resultado | relacion",
      "texto_usuario": "diagnóstico por imagen de cáncer de mama",
      "etiqueta_canonica": {"es": "cáncer de mama", "en": "breast cancer"},
      "nucleo": true,
      "terminos": [
        {"texto": "cáncer de mama",       "idioma": "es", "tipo": "canonico",   "origen": "usuario"},
        {"texto": "neoplasias de la mama","idioma": "es", "tipo": "sinonimo",   "origen": "modelo"},
        {"texto": "breast cancer",        "idioma": "en", "tipo": "traduccion", "origen": "modelo"},
        {"texto": "breast neoplasms",     "idioma": "en", "tipo": "sinonimo",   "origen": "modelo"}
      ],
      "mas_amplios": ["oncología"],
      "mas_estrechos": ["cáncer de mama triple negativo"],
      "polisemia": null
    }
  ],
  "exclusiones": [{"texto": "chatgpt", "alcance": "tema"}],
  "descartado_del_prompt": ["necesito", "información sobre", "efectos de"],
  "correcciones": [{"original": "concecuencias", "corregido": "consecuencias"}],
  "ambiguedad": null
}
```

### 4.2 Reglas para el modelo (resumen del prompt)

- Un **concepto** es una idea investigable, no un fragmento del texto. «Control de drones autónomos en entornos urbanos» son tres conceptos: drones (con «vehículos aéreos no tripulados», «UAV», «unmanned aerial vehicles»), control/navegación autónoma, entorno urbano.
- Por cada concepto núcleo, entre 3 y 8 términos: forma canónica, sinónimos reales de uso académico, siglas, y traducción al inglés (y al portugués si el idioma de la consulta es `pt` o el tema es regional).
- Las palabras de relación (*efecto, impacto, influencia, uso, aplicación, relación, avances, causas*) **no son conceptos**: se marcan `rol: relacion` y se tratan según la sección 6.3.
- No inventar términos que cambien el tema. Si un sinónimo es dudoso, omitirlo.
- Si el concepto es polisémico («bancos», «jaguares»), rellenar `polisemia` con los sentidos y no generar cadena hasta resolver (ver 5.5).
- Devolver solo JSON válido según el esquema.

### 4.3 Cómo conseguir que un modelo de 4B lo haga bien

- **Few-shot con ejemplos revisados:** reutilizar la infraestructura RAG existente, pero con ejemplos `tema → mapa de conceptos ideal`, no solo «elige entre planes». Con 5-10 ejemplos buenos por área (salud, ingeniería, ciencias sociales, humanidades) la calidad sube notablemente.
- **Tareas pequeñas:** si el JSON completo falla, partir en dos llamadas: (a) extraer conceptos y roles; (b) expandir cada concepto por separado. Los modelos pequeños expanden mejor un concepto a la vez.
- **Decodificación estructurada:** usar generación restringida por esquema (GBNF en llama.cpp, que ya usan) para eliminar JSON inválido.
- **Temperatura baja** (0–0.3) para la extracción y algo mayor (0.5–0.7) solo si se quiere diversidad en sinónimos; combinar con la autocrítica.
- **Autoconsistencia opcional:** generar 2-3 expansiones y conservar los términos que aparecen en al menos 2 (barato y reduce alucinaciones léxicas).

---

## 5. Guardas en lugar de lista blanca

Se sustituye "solo términos comprobados" por un conjunto de comprobaciones automáticas. Un término del modelo entra si pasa las guardas; si no, se descarta y se registra para análisis.

### 5.1 Guarda de forma (determinista, obligatoria)

- Parser booleano sobre la cadena final: paréntesis balanceados, ningún operador huérfano, ningún operando vacío.
- Ningún operando empieza o termina por una palabra vacía (`y`, `la`, `de`, `sus`, `para`…) salvo que esté entre comillas y sea parte legítima de la frase.
- Ningún operando duplicado ni contenido en otro del mismo grupo `OR`.
- Operandos de más de ~4 palabras sin comillas → error (señal de bloque sin descomponer).

### 5.2 Guarda de cobertura (determinista)

- Todo concepto núcleo del mapa aparece en la cadena en al menos un término.
- Toda exclusión pedida aparece como `NOT` en la variante que la admita, o consta como no aplicada.
- Ningún concepto del prompt se pierde en silencio.

### 5.3 Guarda de deriva (semántica, barata)

- Con `multilingual-e5-small` (ya desplegado), calcular similitud coseno entre cada término propuesto y la etiqueta canónica del concepto (recordar el prefijo `query:` de e5). Descartar por debajo de un umbral calibrado con tus casos (empezar cerca de 0.80 y ajustar).
- Opcional: segunda pasada del LLM con la pregunta cerrada «¿«X» es sinónimo, traducción o variante de uso de «Y» en literatura académica? Responde sí/no». Un 4B responde bien preguntas cerradas.
- Los **términos más amplios** nunca entran en la cadena precisa y solo opcionalmente en la amplia. Los **más estrechos** solo como sugerencia.

### 5.4 Presupuesto

- Máximo 8 términos por concepto y ~25 términos por cadena. Más que eso suele degradar la precisión y excede los límites de longitud de varios buscadores.
- Los operandos del grupo `OR` se ordenan por procedencia (`usuario` > `vocabulario` > `modelo`) y se recorta por el final si hay exceso.

### 5.5 Guarda de polisemia

- Si el modelo marca `polisemia`, el agente pregunta («¿bancos financieros o bancos de datos/peces?») o, si el usuario rechaza precisar, genera una cadena por sentido y lo dice.
- Esto toca los casos REV-043 («bancos») y REV-044 («jaguares»), que hoy pasan sin aclaración.

### 5.6 Qué se conserva del sistema actual

Los vocabularios revisados (`equivalents-v1`, UNESCO) **no se eliminan**: se vuelven una fuente más con `origen: vocabulario`, que gana desempate frente al modelo y puede saltarse la guarda de deriva. Pasan de ser un filtro obligatorio a ser un refuerzo.

---

## 6. Renderizado

### 6.1 Tres variantes por intención

| Variante | Para qué | Construcción |
| --- | --- | --- |
| **Precisa** | Poco ruido, buen punto de partida | Un término canónico entre comillas por concepto núcleo, unidos con `AND`. Facetas de relación solo si son relevantes. |
| **Amplia** | Revisión exploratoria | Cada concepto como grupo `OR` con sinónimos y siglas (ES + EN), unidos con `AND`. |
| **Bilingüe** | Literatura internacional | Igual que la amplia, pero con los grupos en inglés y español combinados. Considerar una versión solo en inglés. |

La plataforma puede mostrar hasta tres; el límite actual de tres cadenas por plataforma ya lo admite.

### 6.2 Reglas de renderizado

- **Comillas** en todo término de más de una palabra. En la cadena genérica se asumen siempre; en plataformas, registrar la plantilla en el catálogo de sintaxis (ver 7).
- **Paréntesis** para cada grupo `OR`. Si la plataforma no los admite, repartir en varias cadenas como ya se hace.
- **Acentos:** decidir una política única. Recomendado: conservar acentos y `ñ` en la cadena (los buscadores académicos los normalizan o los prefieren) y dejar la versión sin acentos como término adicional solo si el catálogo lo requiere. Hoy hay inconsistencia: `diagnostico` sin tilde pero `diseño` con ñ.
- **Truncamiento** (`educ*`, `neurodegenerat*`): solo en la variante amplia, solo si la plataforma lo declara, y nunca sobre raíces de menos de 5 letras.
- **Exclusiones:** `NOT` solo para exclusión inequívoca de un concepto; una negación como «no ambiental» (REV-039) se convierte en `NOT`, no se deja como texto.

### 6.3 Palabras de relación (efecto, impacto, causas…)

Hoy se incrustan como operandos (`efectos negativos AND y positivos de la energia nuclear`). Propuesta:

- **Por defecto, se descartan.** Agregan ruido y casi todo artículo sobre un tema habla de "efectos".
- **Si son la faceta central** («causas de la deserción», «efectos del desempleo»), se agrega un grupo opcional en la variante precisa: `(causas OR factores OR determinantes)`. Es una decisión del modelo registrada en `rol: relacion`.
- **Nunca en la variante amplia.**

### 6.4 Metadatos de poblaciones y rangos

- «adolescentes entre 13 y 18 años» → concepto `adolescentes` + sinónimos (`jóvenes`, `adolescents`). El rango numérico pasa a sugerencia («filtrar por edad si el buscador lo permite»), no a un operando literal.

---

## 7. Plataformas y filtros: desacoplar

### 7.1 Cadena primero, plataforma después

- La cadena se genera siempre, con o sin cobertura de catálogo.
- Si no hay correspondencia, el estado sigue siendo `ok` y la plataforma se omite. `informacion_insuficiente` queda para aclaraciones reales, no para falta de cobertura.
- El mensaje «no se encontró correspondencia disciplinar» es un dato interno; el usuario ve «Aquí tienes tu cadena. Para este tema no tengo plataformas específicas en el catálogo».

### 7.2 Umbral para recomendar plataforma

- Si la puntuación del mejor programa es 0.35 con una sola área coincidente (el patrón actual) y la justificación dice "no se respalda de forma completa", **no recomendar**. Hoy se recomienda igualmente y resulta incoherente con el contenido (p. ej. cáncer de mama → ingeniería de sistemas).
- Revisar la política disciplinar de modo que una coincidencia por un solo área genérica (`004 ciencia de la computación`) no baste para temas que tienen un dominio principal claro (salud).
- Verificar por qué las 68 recomendaciones son DOAJ: puede ser el catálogo de prueba o el ordenamiento; conviene confirmarlo antes de evaluar.

### 7.3 Catálogo de sintaxis

- Registrar para cada plataforma: frase exacta (comillas), truncamiento, campos (título, resumen, palabras clave), límite de longitud, operadores y si distingue mayúsculas en `AND/OR/NOT`.
- Con eso, la variante por plataforma puede usar `"frase exacta"` y campos de título/resumen. Hoy se evita por prudencia.

### 7.4 Justificaciones

- Promedio actual: 357 caracteres de texto repetitivo con las mismas cautelas en todas las respuestas.
- Propuesta: una justificación corta y específica («Esta cadena combina tres conceptos con sus sinónimos en español e inglés; ajusta si ves demasiado ruido»), y mover las cautelas genéricas a un único aviso al pie.

---

## 8. Modelo

### 8.1 Evaluar antes de cambiar

El modelo de 4B no es el único cuello de botella, pero la expansión léxica es la tarea donde el tamaño más se nota, sobre todo en español y portugués. Pruebas recomendadas, con el conjunto de evaluación de la sección 9:

| Opción | Cuándo tiene sentido |
| --- | --- |
| Mantener Qwen3-4B con few-shot + decodificación restringida | Si las métricas de la sección 9 mejoran lo suficiente |
| Modelo mayor solo para el mapa de conceptos (por ejemplo, un Qwen3 de 14B/30B-A3B o equivalente) | Si el 4B falla en sinónimos/traducciones aunque se le ayude |
| Dos modelos: 4B para clasificación y flujo, mayor para el mapa | Compromiso entre latencia y calidad |
| LoRA sobre el 4B con pares `tema → mapa` revisados | Si hay datos suficientes (cientos) y se quiere mantener autoalojado |

### 8.2 Destilación

Generar offline un conjunto grande de mapas de conceptos con un modelo más fuerte, hacer que un bibliotecario revise una muestra y usarlo para (a) alimentar el RAG de ejemplos y (b) afinar el modelo pequeño. Ya tienes el flujo editorial de revisión del RAG; solo cambia el tipo de ejemplo.

### 8.3 Vocabularios como apoyo (no como restricción)

Incorporar como fuentes adicionales con `origen: vocabulario`:

- **DeCS/MeSH** (ES/EN/PT): salud, que es una parte grande de tus casos.
- **AGROVOC**: agricultura y ambiente.
- **OpenAlex Topics/Concepts**: cobertura general multilingüe.
- Revisar la licencia de cada uno antes de incorporarlo.

---

## 9. Evaluación (imprescindible)

Hoy la prueba verifica la salida del agente, no la calidad de la búsqueda. Sin esto no se puede saber si un cambio mejora o empeora.

### 9.1 Evaluación automática con resultados reales

- Ejecutar cada cadena contra una API abierta (DOAJ u OpenAlex; verificar la sintaxis de operadores y comillas que admiten) y registrar: número de resultados, si es 0, y si es excesivo para el tema.
- **Juez LLM** con rúbrica sobre los 20 primeros títulos/resúmenes: pertinencia 0–2 por resultado. Usar un modelo distinto del que genera para evitar sesgo.
- Comparar siempre contra la línea base actual (las cadenas de la corrida `2026-12-11-boolean-regression`).

### 9.2 Conjunto dorado

- 30–50 temas (incluir los 79 casos existentes), cada uno con **3–5 artículos relevantes conocidos** elegidos por un humano.
- Métrica: porcentaje de esos artículos que aparecen en los primeros N resultados (recall de elementos conocidos).
- Cadena ideal escrita por un bibliotecario para una submuestra, usada como referencia cualitativa.

### 9.3 Métricas que sustituyen al «≥8 términos»

| Métrica | Objetivo inicial |
| --- | --- |
| % de cadenas que pasan el validador de forma | 100 % |
| % de cadenas con frases exactas entre comillas | >95 % |
| Alternativas por concepto núcleo (media) | ≥3 |
| % de cadenas amplias con grupo en inglés | >80 % |
| % de cadenas con 0 resultados | <2 % |
| Recall de artículos conocidos (variante amplia) | Mejorar frente a la línea base |
| Pertinencia media del juez (variante precisa) | Mejorar frente a la línea base |
| % de términos del modelo descartados por deriva | Seguimiento; si es muy alto, ajustar prompt |

### 9.4 Pruebas de regresión con los casos ya observados

| Caso | Fallo actual | Debe cumplirse |
| --- | --- | --- |
| REV-045 | `ia AND y sus efectos AND niños` | «IA» expandida a `"inteligencia artificial"`/AI; sin «y sus efectos»; `niños` ↔ children |
| REV-036 | `efectos psicologicos AND y sociales y economicos...` | Conceptos: desempleo juvenil; sin conector; facetas psicológica/social/económica como grupo si procede |
| REV-054 | `efectos negativos AND y positivos de la energia nuclear` | Concepto núcleo: energía nuclear; sin ruido retórico |
| REV-046 | `sus concecuencias` | Typo corregido; «consecuencias» tratada como relación |
| REV-039 | `...y no ambiental` | Exclusión o concepto separado; no se busca «ambiental» |
| REV-047 | `uso del celu AND estudiantes` | «celu» → teléfono móvil / smartphone |
| REV-033 | `para tratar aguas residuales industriales AND uso de microorganismos` | Sin «para tratar»/«uso de»; conceptos: microorganismos, aguas residuales, tratamiento |
| REV-040 | `...adolescentes entre 13 y 18 años` | Rango fuera del operando; `adolescentes` expandido |
| REV-043/044 | Cadena sin aclaración | Pregunta de polisemia |
| REV-008 | Tres cadenas para `agua` | Aclaración o sugerencia de facetas antes de buscar |
| CASE-001/004/027 | `informacion_insuficiente` con cadena válida | Estado `ok`, advertencia de cobertura solo interna |
| CASE-002/REV-054/CASE-003 | Programa/plataforma incoherente | Sin recomendación de plataforma, o con correspondencia plausible |

---

## 10. Cambios concretos en el flujo documentado

| Sección | Cambio |
| --- | --- |
| 7.5 | Añadir al contrato de `classify_intent` (o llamada nueva) el mapa de conceptos descrito en la sección 4. |
| 8.4 | Sustituir la regla "vuelve al texto extraído si añade/pierde vocabulario" por las guardas de cobertura y deriva (5.2, 5.3). Permitir correcciones registradas en `correcciones`. |
| 9 | Reducir `informacion_insuficiente` a aclaraciones reales. Añadir el caso de polisemia explícito. |
| 10.4 | Un fallo de correspondencia disciplinar ya no genera "información insuficiente"; solo omite plataforma. |
| 11.3 | Registrar plantillas de frase exacta, truncamiento y campos por plataforma. |
| 12.1–12.2 | YAKE pasa a ser una ayuda para priorizar, no la fuente de los bloques. Los bloques salen del mapa de conceptos. |
| 12.4 | Vocabularios revisados y UNESCO se vuelven fuentes con `origen: vocabulario`, no un filtro obligatorio. |
| 12.5 | Traducción por concepto en lugar de todo o nada; generación de variante bilingüe y de variante solo en inglés. |
| 12.6 | Reutilizar el RAG para ejemplos `tema → mapa`, no solo para elegir entre agrupaciones. |
| 13.1 | Eliminar «ocho expresiones» como objetivo. Sustituir por el presupuesto de 5.4 y las métricas de 9.3. |
| 13.5–13.6 | La cadena genérica deja de ser un "último recurso": es la salida base, siempre presente. |
| Frontend | Mostrar las variantes con etiqueta («Precisa», «Amplia», «Bilingüe») y copiar con un clic. |

---

## 11. Hoja de ruta por fases

### Fase 0 — Línea base (1–2 días)
- Montar la ejecución de cadenas contra DOAJ/OpenAlex y el juez LLM.
- Medir la corrida actual con las métricas de 9.3 y guardar como referencia.
- **Criterio de salida:** tabla de métricas de la línea base.

### Fase 1 — Arreglos deterministas (2–4 días)
- Limpieza de conectores y andamiaje retórico; descomposición de bloques largos.
- Comillas en frases; política de acentos.
- Validador de forma (5.1) integrado en el flujo, con rechazo/corrección automática.
- Corrección ortográfica asistida y relajación de 8.4.
- **Criterio de salida:** los 12 casos con conectores filtrados desaparecen; 100 % pasa el validador.

### Fase 2 — Mapa de conceptos y variantes (1–2 semanas)
- Esquema, prompt, decodificación restringida y few-shot vía RAG.
- Guardas de cobertura, deriva y presupuesto (5.2–5.4).
- Renderizado en tres variantes con traducción por concepto.
- **Criterio de salida:** mejora medible frente a la línea base en recall y pertinencia, sin aumento de cadenas con 0 resultados.

### Fase 3 — Desacople de plataformas y estados (3–5 días)
- Cadena siempre presente; plataforma opcional con umbral.
- Justificaciones cortas.
- Polisemia con pregunta de aclaración.
- **Criterio de salida:** `informacion_insuficiente` solo para aclaraciones; sin recomendaciones incoherentes en los casos de regresión.

### Fase 4 — Calidad del modelo y vocabularios (continuo)
- Comparar 4B vs. modelo mayor en el mapa de conceptos.
- Destilación y revisión editorial de ejemplos; LoRA si compensa.
- Incorporar DeCS/MeSH y AGROVOC como fuentes de apoyo.
- **Criterio de salida:** decisión documentada sobre el modelo con datos de la evaluación.

---

## 12. Riesgos y mitigaciones

| Riesgo | Mitigación |
| --- | --- |
| El modelo introduce deriva temática | Guarda de similitud, autocrítica, procedencia por término, umbral calibrado con casos reales |
| Cadenas demasiado largas o amplias | Presupuesto por concepto y por cadena; separar precisa/amplia |
| El 4B alucina traducciones o siglas | Autoconsistencia (2-3 muestras), vocabularios como desempate, pregunta cerrada de verificación |
| Los buscadores interpretan distinto las comillas/operadores | Registrar sintaxis por plataforma; probar contra la API; marcar la cadena genérica como "a adaptar" |
| Latencia por llamadas extra | Combinar mapa+autocrítica en una llamada si el modelo lo permite; caché por tema; modelo grande solo en ese paso |
| Mejoras que no se pueden demostrar | La fase 0 es previa a cualquier cambio y las métricas se revisan en cada fase |
| Regresiones en casos que hoy funcionan | Mantener los 79 casos como suite de regresión con las comprobaciones de 9.4 |

---

## 13. Ejemplos antes/después

### CASE-002 — «Inteligencia artificial en diagnóstico por imagen de cáncer de mama»

**Antes:**
```
inteligencia artificial AND diagnostico por imagen de cancer de mama
```
**Después (amplia):**
```
("inteligencia artificial" OR "aprendizaje automático" OR "aprendizaje profundo" OR "artificial intelligence" OR "machine learning" OR "deep learning")
AND ("diagnóstico por imagen" OR imagenología OR mamografía OR "diagnostic imaging" OR mammography)
AND ("cáncer de mama" OR "neoplasias de la mama" OR "breast cancer" OR "breast neoplasms")
```
**Después (precisa):**
```
"inteligencia artificial" AND "diagnóstico por imagen" AND "cáncer de mama"
```

### REV-045 — «La IA y sus efectos en los niños»

**Antes:**
```
ia AND y sus efectos AND niños
```
**Después (amplia):**
```
("inteligencia artificial" OR IA OR "artificial intelligence" OR AI)
AND (niños OR infancia OR "población infantil" OR children OR childhood)
```
Palabras de relación descartadas; «IA» expandida; sin conectores.

### REV-054 — «Efectos negativos y positivos de la energía nuclear»

**Antes:**
```
efectos negativos AND y positivos de la energia nuclear
```
**Después (amplia):**
```
("energía nuclear" OR "energía atómica" OR "nuclear energy" OR "nuclear power")
AND (impacto OR riesgos OR beneficios OR impact OR risks OR benefits)
```
Aquí «efectos negativos y positivos» es la faceta central, así que se conserva como grupo opcional de relación y no como operando literal.

### REV-039 — «Energías renovables desde una perspectiva económica y no ambiental»

**Antes:**
```
energias renovables desde una perspectiva economica y no ambiental
```
**Después:**
```
("energías renovables" OR "energía renovable" OR "renewable energy")
AND (economía OR economía de la energía OR economics OR "economic analysis")
AND NOT ("impacto ambiental" OR "environmental impact")
```
La variante que admita `NOT` lo aplica; si no, se informa como exclusión no aplicada.

---

## 14. Resumen en una frase

Dejar que el modelo diseñe un mapa de conceptos con sinónimos, siglas y traducciones; usar guardas automáticas de forma y deriva en vez de listas cerradas; renderizar en variantes precisa, amplia y bilingüe con frases entre comillas; desacoplar la cadena de la cobertura del catálogo; y medir todo ejecutando las cadenas en buscadores reales.
