# Resultados de las pruebas del agente

Las corridas anteriores se conservan en `quality-runs/`. La línea base previa a los cambios es `rag-search-2026-12-11-concept-map/final` (79 casos y 264 cadenas). Su pertinencia en DOAJ ya se evaluó con un juez separado; sus DOI candidatos siguen pendientes de revisión humana.

## Validación en Modal

**Corrida `rag-search-2026-12-12-agent-plan`.** La muestra de arranque en Modal GPU terminó con **5/5 casos `ok` y 19 cadenas**. La generación sobre el conjunto histórico completo terminó con **79/79 casos ejecutados, 73 `ok`, 6 solicitudes de aclaración y 198 cadenas**; no hubo errores técnicos. Una validación posterior con las correcciones de anclas y vocabulario local repitió los 79 casos con **292 cadenas y 1/73 respaldos**. El primer preflight devolvió `Token missing. Could not authenticate client` ([registro](quality-runs/rag-search-2026-12-12-agent-plan/modal-preflight.log)); se resolvió fijando `MODAL_CONFIG_PATH` a la ruta montada en Docker. Las repeticiones del agente se ejecutan exclusivamente en Modal GPU.

La revisión de evaluación quedó fijada en `8cc388ad9521519dc0874aaed0776d647f65c01f` (`refs/quality/rag-search-2026-12-12-agent-plan-modal`). La referencia se creó con un índice separado, sin cambiar la rama ni el índice de trabajo. El [catálogo de prueba](quality-runs/rag-search-2026-12-12-agent-plan/catalogo-modal.json) conserva los registros públicos de la corrida histórica e incorpora solo los cambios de sintaxis de DOAJ y OpenAlex. No se aplicó la migración al catálogo en uso.

| Entrada fijada | SHA-256 |
| --- | --- |
| Archivo producido por `git archive` para `Agent` | `8cbf6cfc6052c126c5df84727212efe10e0083e75c691712b17092319773245b` |
| Dataset histórico | `7b0bccb8eb96424172ce4a952b7499546d86b52457694ea9e9ccfdc92e87e854` |
| Dataset ampliado | `14bb1687bb9862b9be0062b88be19aa072edd83a0673a548c6b236ffdbda805a` |
| Catálogo de prueba | `4d3711c2e85e1ba3a0598f42f1f0b2097ef41d93be6cee366d7e7ef5b95de6df` |

El ensayo de arranque documentado seleccionó `CASE-001`, `CASE-002`, `CASE-004`, `CASE-024` y `CASE-026`. Se conservan su [traza](quality-runs/rag-search-2026-12-12-agent-plan/modal-smoke.jsonl) y el [registro de arranque](quality-runs/rag-search-2026-12-12-agent-plan/modal-smoke.log). La corrida completa usa el mismo lanzador:

```bash
bash Agent/tests/modal/concept_quality.sh \
  refs/quality/rag-search-2026-12-12-agent-plan-modal \
  quality-runs/rag-search-2026-12-11-concept-map/final/modal.jsonl \
  quality-runs/rag-search-2026-12-12-agent-plan/catalogo-modal.json \
  quality-runs/rag-search-2026-12-12-agent-plan/modal.jsonl
```

La corrida ampliada usa el mismo comando con [`casos-ampliados.jsonl`](quality-runs/rag-search-2026-12-12-agent-plan/casos-ampliados.jsonl) y salidas separadas para `--group desarrollo` y `--group reserva`. Hay 138 casos nuevos y 79 históricos (217 en total). Los 129 prompts paralelos corresponden a 43 temas; sus traducciones se mantienen en la misma partición. Se ejecutaron siete casos de desarrollo (diez turnos); la reserva queda sin ejecutar.

### Resultados de la muestra en Modal

- **Respaldo:** 1/5 (`CASE-002`); el tema quedó descompuesto correctamente pese al mapa incompleto.
- **Traducción al inglés:** 8/10 grupos técnicos donde el inglés estaba permitido. `CASE-004` produjo una variante en portugués y ninguna en inglés.
- **Forma:** ninguna de las 19 cadenas generó una frase entrecomillada de más de cuatro palabras. Las tres cadenas DOAJ conservaron comillas. [Aserciones de la muestra](quality-runs/rag-search-2026-12-12-agent-plan/aserciones-modal-smoke.json).
- **Latencia observada:** p50 189 s; p95 213 s. La medida incluye arranque remoto; `CASE-026` tardó 38 s una vez iniciado el contenedor. [Desglose de latencia, tokens y descartes](quality-runs/rag-search-2026-12-12-agent-plan/metricas-modal-smoke-validado.md).
- **DOAJ:** 4/19 cadenas sin resultados frente a 7/20 en el mapa previo para los mismos cinco casos. La primera cadena visible siguió en 2/5 sin resultados. **OpenAlex:** 0/16 vacías; mediana de 5404 resultados. Estos conteos no miden pertinencia. [Informe por buscador, variante y origen](quality-runs/rag-search-2026-12-12-agent-plan/recuperacion-modal-smoke.md).

El juez independiente `Qwen2.5-1.5B-Instruct` evaluó **34/34 lotes** con la rúbrica 0–2 y sin conocer la cadena ni su versión. En DOAJ, la pertinencia media sobre cadenas con resultados se mantuvo en **1,17/2**. La variante precisa subió de **1,00 a 1,50/2** (4 cadenas por versión); la amplia bajó de **1,46 a 1,00/2** (5 frente a 2 cadenas). En OpenAlex, la media de 16 cadenas fue **1,12/2**, sin comparación histórica en ese motor. Estas cifras corresponden a la muestra de cinco casos y excluyen las cadenas vacías. [Puntuaciones por variante](quality-runs/rag-search-2026-12-12-agent-plan/pertinencia-modal-smoke.json).

### Corrida histórica completa en Modal

- **Forma:** 0 frases generadas con más de cuatro palabras. Las 198 cadenas se distribuyeron en 150 generales, 43 de catálogo y 5 adaptadas a motores nombrados. [Aserciones y traza](quality-runs/rag-search-2026-12-12-agent-plan/aserciones-modal.json).
- **DOAJ:** 52/193 cadenas vacías (26,9 %), frente a 76/264 (28,8 %) en el mapa previo. La primera cadena visible quedó en **24/71 ceros (33,8 %)**. El informe del mapa previo es consolidado y no conserva la marca por cadena, así que la comparación pareada de la primera visible solo existe entre las dos últimas revisiones. `CASE-003` mantuvo 0 en las variantes en español y recuperó 2 en inglés y 2 en bilingüe. [Desglose por variante y origen](quality-runs/rag-search-2026-12-12-agent-plan/recuperacion-modal-doaj.md).
- **Metas pendientes:** 31/73 borradores activaron el respaldo determinista (42,5 %, meta <3 %); la marca diagnostica el borrador inicial y no siempre la cadena final. Se detectó un término en inglés en 73/145 grupos técnicos elegibles (50,3 %, meta >95 %). La latencia p50/p95 por turno fue 48,6/199,6 s en Modal, incluido el arranque remoto. [Métricas y motivos de descarte](quality-runs/rag-search-2026-12-12-agent-plan/metricas-modal.md).
- **Causa observada:** aun con JSON válido, Qwen repitió el tema completo como ancla en los borradores de varios casos. En `REV-034`, `culture of work` se añadió desde UNESCO y no desde las propuestas del modelo. Se añadió un reintento por anclas numeradas y prioridad para las equivalencias locales revisadas. Su [repetición en Modal](quality-runs/rag-search-2026-12-12-agent-plan/modal-anclas.jsonl) usa la revisión `459ad4fad7ef92dbb8cb6597d5cb96c0834f72e7`.

#### Regresión de anclas y traducciones

La repetición de **14 casos** con la revisión `459ad4fad7ef92dbb8cb6597d5cb96c0834f72e7` terminó con **14/14 respuestas `ok` y 67 cadenas**, sin frases de más de cuatro palabras. Los mapas con respaldo bajaron de **10/14 a 1/14**; los grupos técnicos sin inglés pasaron de **11 a 0**. Diez casos cambiaron al menos una cadena, cuatro conservaron exactamente las mismas y ninguno perdió cobertura temática.

- **Respaldo restante:** `CASE-003` sigue marcado como `cobertura_insuficiente` por `america` y `latina`. Sus cuatro cadenas sí incluyen `"América Latina"`; el diagnóstico compara el borrador antes de añadir esa ancla geográfica, por lo que la marca no refleja una cadena incompleta.
- **Cadenas observadas:** `CASE-002` conservó la separación entre `"diagnóstico por imagen"` y `"diagnóstico por imágenes"`. `CASE-007` mantuvo la descomposición previa de «centros de datos» y «refrigeración líquida» en términos sueltos (`centros AND datos AND refrigeración AND líquida`), lo que evita frases largas pero pierde la frase exacta. `CASE-009`, `CASE-017`, `CASE-024`, `REV-034`, `REV-042`, `REV-048` y `REV-051` recuperaron variantes en inglés que antes faltaban o quedaban en respaldo. [Aserciones](quality-runs/rag-search-2026-12-12-agent-plan/aserciones-anclas.json), [comparación por caso](quality-runs/rag-search-2026-12-12-agent-plan/regresion-anclas.md) y [salida completa con prompts](quality-runs/rag-search-2026-12-12-agent-plan/modal-anclas.jsonl).
- **DOAJ:** la primera cadena visible no cambió en ningún caso; hubo **9/13 ceros**, igual que antes. Las variantes añadidas produjeron **21/65 cadenas vacías** frente a **20/54** en las cadenas previas de los mismos casos. El único aumento neto fue `CASE-024`, con 5/5 cadenas vacías; los demás casos no empeoraron su primera visible. [Recuperación pareada](quality-runs/rag-search-2026-12-12-agent-plan/recuperacion-anclas-doaj.md).

#### Validación histórica con las correcciones

La revisión `5d52ee6e60869dbf37c2eb71880bd9fde784ff7c` repitió los **79 casos históricos** con el mismo catálogo. Terminaron **79/79**, con **73 `ok` y 6 aclaraciones**, las mismas que antes. Se generaron **292 cadenas**: 225 generales, 61 de catálogo y 6 adaptadas. No hubo frases de más de cuatro palabras. [Aserciones](quality-runs/rag-search-2026-12-12-agent-plan/aserciones-vocabulario-full.json).

- **Respaldo:** **1/73** borradores (1,4 %, meta <3 %), frente a 31/73. El único restante es `CASE-003`, cuyo mapa final sí cubre América Latina.
- **Traducción:** **147/150** grupos técnicos con inglés donde ese idioma es admisible (98 %, meta >95 %), frente a 73/145. Quedaron `pymes`, `IA los niños` y `fake news`; las dos primeras requieren revisión semántica y la tercera ya está en inglés pero se registró como término en español. `CASE-004` no entra en la métrica porque su filtro limita a español y portugués.
- **Latencia:** p50/p95 por turno **40,8/269,3 s**, frente a 48,6/199,6 s. La mediana bajó; la cola subió por las llamadas adicionales de anclas y traducciones. [Métricas y rechazos](quality-runs/rag-search-2026-12-12-agent-plan/metricas-vocabulario-full.md).
- **DOAJ:** **61/286** cadenas vacías (21,3 %), frente a 52/193 (26,9 %). La **primera cadena visible no mejoró**: 24/71 ceros (33,8 %) en ambas revisiones. La variante precisa, sumando generales y de plataforma, quedó en **37/101 ceros (36,6 %)** frente a 38/100 (38,0 %); en generales con comillas fue 36,5 % (35,3 % antes). Sigue lejos de la meta <15 %. Las variantes añadidas bajan la tasa global pero no la primera respuesta: nueve casos cambian, `REV-046` mejora de 2 a 0 ceros y `REV-047` empeora de 0 a 1. [Recuperación pareada](quality-runs/rag-search-2026-12-12-agent-plan/recuperacion-vocabulario-doaj.md).
- **Pertinencia:** el juez ciego `Qwen2.5-1.5B-Instruct` calificó **158/158 lotes** válidos. La media sobre cadenas con resultados subió de **1,44 a 1,47/2**; la variante precisa pasó de **1,465 a 1,492/2** y la bilingüe de 1,469 a 1,507/2. La amplia mejoró de 1,372 a 1,402/2. Son los primeros 20 artículos de cada cadena, con títulos y resúmenes truncados a 850 caracteres; excluyen cadenas vacías y no sustituyen una revisión humana. [Puntuaciones por variante](quality-runs/rag-search-2026-12-12-agent-plan/pertinencia-vocabulario-doaj.md).

La mejora no es uniforme. `CASE-008` pasó de `"Baterías de estado sólido" AND "alta conductividad iónica"` a seis términos sueltos (`Baterías AND estado AND sólido AND alta AND conductividad AND iónica`), con el sentido incorrecto de `estado` en la variante amplia. El borrador del modelo ignoró las pistas literales correctas; no fue un fallo del respaldo. `REV-045` conserva el ancla defectuosa `"IA los niños"` y `REV-047` la forma coloquial sin corregir `"celu a los estudiantes"`; `CASE-030` deja `"Diseño centrado" AND usuario`. Las tres primeras cadenas devolvieron cero en DOAJ. Estos casos quedan como objetivos de la siguiente corrección semántica.

La recuperación de esta revisión se cierra con DOAJ. La corrida de OpenAlex se detuvo por decisión del equipo tras 54 de 225 cadenas generales; su salida parcial no se usa como evidencia y queda en [openalex-vocabulario-full-parcial.jsonl](quality-runs/rag-search-2026-12-12-agent-plan/openalex-vocabulario-full-parcial.jsonl). No se repiten búsquedas en ninguno de los dos motores.

### Primera muestra multilingüe y de diálogo en Modal

Hubo 7 turnos `ok`, 2 solicitudes de aclaración y 1 respuesta `fuera_de_tema`. Aparecieron fórmulas de petición en algunas cadenas, una aclaración innecesaria con «among» y una selección incorrecta después de «bancos de sangre».

La [repetición de los mismos turnos en Modal](quality-runs/rag-search-2026-12-12-agent-plan/modal-multilingue-r02.jsonl), con la revisión `60c6166d0628ab0dd6e13eb47e03b8429a0a9158`, dio **9 turnos `ok` y 1 aclaración intencional** («bancos»). Corrigió las dos erratas, quitó el texto de petición, mantuvo el filtro de inglés al continuar y lo retiró al iniciar «biodiversidad marina». Al elegir «bancos de sangre», devolvió únicamente ese sentido. La expresión booleana original conservó sus operadores y comillas.

La variante amplia en inglés de `NEW-001-en` aún incluyó `social alienation` como equivalente de `social isolation`. La traza atribuye ese término a UNESCO, por lo que se registraron ambos conceptos con identificadores distintos en el vocabulario local. La [comprobación en Modal](quality-runs/rag-search-2026-12-12-agent-plan/modal-vocabulario.jsonl) con la revisión `5d52ee6e60869dbf37c2eb71880bd9fde784ff7c` ([aserciones](quality-runs/rag-search-2026-12-12-agent-plan/aserciones-vocabulario.json)) eliminó esa equivalencia: el caso quedó con `"social isolation" AND "family caregivers"` en la cadena precisa y perdió la variante amplia, cuya única alternativa era el término erróneo.

`NEW-001-pt` también mejoró en la misma comprobación: pasó de una sola cadena en portugués a tres, con `"social isolation" AND "family caregivers"` en inglés y una bilingüe. Los identificadores locales permitieron aceptar la traducción correcta que antes se descartaba por el conflicto con UNESCO.

`TURN-02` se repitió con la misma revisión y mantuvo cuatro cadenas en portugués, sin inglés. En ese turno el usuario pidió explícitamente «em português»; el filtro de idioma restringe la búsqueda a `pt`, por lo que la ausencia de inglés es correcta. La mejora de vocabulario no alteró ese caso. [Salida de la comprobación](quality-runs/rag-search-2026-12-12-agent-plan/modal-vocabulario-pt.jsonl).

#### CASE-001

**Prompt:** Dieta mediterránea y prevención cardiovascular en adultos mayores.

- **Precisa:** `"Dieta mediterránea" AND "prevención cardiovascular" AND "adultos mayores"`
- **Amplia:** `"Dieta mediterránea" AND "prevención cardiovascular" AND ("adultos mayores" OR "personas mayores" OR ancianos)`
- **Inglés:** `"Mediterranean diet" AND "cardiovascular prevention" AND (elderly OR "older adults")`
- **Bilingüe:** `("Dieta mediterránea" OR "Mediterranean diet") AND ("prevención cardiovascular" OR "cardiovascular prevention") AND ("adultos mayores" OR elderly OR "personas mayores" OR ancianos OR "older adults")`

#### CASE-002

**Prompt:** Inteligencia artificial en diagnóstico por imagen de cáncer de mama.

- **Precisa:** `"inteligencia artificial" AND "diagnóstico por imagen" AND "cáncer de mama"`
- **Amplia:** `"inteligencia artificial" AND ("diagnóstico por imagen" OR "diagnóstico por imágenes") AND ("cáncer de mama" OR "neoplasias de la mama")`
- **Inglés:** `"artificial intelligence" AND "diagnostic imaging" AND ("breast neoplasms" OR "breast cancer")`
- **Bilingüe:** `("inteligencia artificial" OR "artificial intelligence") AND ("diagnóstico por imagen" OR "diagnostic imaging" OR "diagnóstico por imágenes") AND ("cáncer de mama" OR "breast neoplasms" OR "neoplasias de la mama" OR "breast cancer")`

#### CASE-004

**Prompt:** COVID-19 y atención primaria en Brasil, en español o portugués.

- **Precisa:** `COVID-19 AND "atención primaria" AND Brasil`
- **Amplia:** `(COVID-19 OR COVID) AND ("atención primaria" OR "atención primaria de salud") AND Brasil`
- **Portugués:** `(COVID OR COVID-19) AND ("atenção básica" OR "atenção primária") AND Brasil`
- **Bilingüe:** `(COVID-19 OR COVID) AND ("atención primaria" OR "atenção básica" OR "atención primaria de salud" OR "atenção primária") AND Brasil`

#### CASE-024

**Prompt:** Microplásticos como vectores de contaminantes en agua dulce.

- **General, precisa:** `Microplásticos AND "vectores de contaminantes" AND "agua dulce"`
- **DOAJ, precisa:** `Microplásticos AND "vectores de contaminantes" AND "agua dulce"`

#### CASE-026

**Prompt:** Superconductores de alta temperatura.

- **General, precisa:** `"Superconductores de alta temperatura"`
- **General, inglés:** `"high-temperature superconductors"`
- **General, bilingüe:** `("Superconductores de alta temperatura" OR "high-temperature superconductors")`
- **DOAJ, precisa:** `"Superconductores de alta temperatura"`
- **DOAJ, inglés:** `"high-temperature superconductors"`

## Comprobaciones previas

En las trazas del mapa anterior, `REV-038` marcaba «especialmente» como cobertura faltante y `REV-048` marcaba «aplicado». `REV-042` también devolvió el tema completo, aunque su traza no registró cobertura faltante. Por eso las trazas nuevas separan el descarte de grupos, el reintento y el respaldo final.

| Comprobación | Resultado |
| --- | --- |
| Respaldo determinista | 72 casos históricos con tema previamente validado. `REV-038`, `REV-042`, `REV-048` y `REV-056` producen tres grupos sin copiar la consulta como una sola frase. |
| Sintaxis de DOAJ | **PASS:** comillas, agrupación, exclusión y exclusión limitada a título/resumen. El truncamiento en la búsqueda estándar devolvió HTTP 400. [Sonda](quality-runs/rag-search-2026-12-12-agent-plan/sonda-doaj-campos.json). |
| Sintaxis de OpenAlex | **PASS:** comillas, agrupación y `NOT`. Truncamiento rechazado en `search` y aceptado en `search.exact`. [Sonda](quality-runs/rag-search-2026-12-12-agent-plan/sonda-openalex.json). |
| Recuperación en ambos motores | 24 cadenas de una versión previa del respaldo, correspondientes a 6 casos. DOAJ: 7/24 cadenas vacías y 4/6 primeras cadenas vacías. OpenAlex: 0/24 vacías, mediana de 7942 resultados. [Informe](quality-runs/rag-search-2026-12-12-agent-plan/recuperacion.md). |
| `CASE-003` | DOAJ: 0 para precisa y amplia; 2 para inglés y bilingüe. OpenAlex: 2355, 2719, 6455 y 9751, respectivamente. |
| Calibración E5 | 156 pares anotados, incluidos pares inversos, en español, inglés y portugués. El barrido exploratorio arrojó 44,4 % de falsos positivos en reserva para equivalencias y 59,3 % para traducciones. Se conserva `0.80` como filtro preliminar; esos cosenos no justifican aceptar un equivalente sin revisión contextual. [Datos](quality-runs/rag-search-2026-12-12-agent-plan/e5-validacion.jsonl). |
| Pruebas de software previas | Una revisión intermedia pasó 280 pruebas unitarias de Agent y el lint del componente de chat. La última suite local se interrumpió. En Django pasaron las 2 pruebas del catálogo sembrado; las 19 del chat fallaron por configuración incompleta del entorno de pruebas. |

**Pendiente de evidencia:** recall con DOI revisados, verificación en vivo de adaptadores distintos de DOAJ/OpenAlex y metas de recuperación sobre el conjunto ampliado. La recuperación de OpenAlex en la revisión final no se completó porque el equipo decidió no repetir búsquedas. Redalyc, Dialnet y Latindex conservan salida general. Se usan vocabularios revisados y guardas de forma; no se incorporó un diccionario multilingüe de frecuencia. En `CASE-004`, `COVID` es una denominación de la enfermedad; `SARS-CoV-2` y el término genérico `coronavirus` no se tratan como equivalentes.

### Estado de la hoja de ruta

| Fase | Entrega y criterio que queda abierto |
| --- | --- |
| A · Regresiones | `concept_map.build_map` limita y descompone frases, separa población y región y registra por qué usa el respaldo. La validación histórica quedó en 1/73 respaldos (1,4 %), por debajo del 3 %. |
| B · Plataformas | `render_variants` usa variantes monolingües por plataforma; las dos sondas de API pasaron. `ChatResponseView` limita las cadenas visibles y agrupa variantes. |
| C · Medición | Quedaron el segundo índice y la separación por variante, origen y primera visible. La pertinencia@20 de DOAJ quedó en 1,47/2 con 158/158 lotes válidos. Falta aprobar DOI para recall; la recuperación en OpenAlex no se completó por decisión del equipo. |
| D · Calidad semántica | `AgentRuntime.review_map` exige clasificación y sustitución en contexto; registra motivos y similitud. Los umbrales exploratorios de E5 no se promovieron a producción. |
| E · Variantes | `render_variants` añade inglés y portugués completos cuando existen los términos y el idioma está permitido. La cobertura de traducción quedó en 147/150 (98 %). La variante precisa sigue en 36,6 % de ceros en DOAJ (36,5 % en generales con comillas), por encima de la meta <15 %; añadir variantes no corrige la primera respuesta. |
| F · Producto | Orientación para acotar, filtros sugeridos y adaptadores de buscadores explícitos. La documentación distingue adaptación sintáctica y cobertura editorial. |
| G · Modelo | No se tomó una decisión de cambio de modelo: la hoja de ruta la condiciona a la evidencia de la fase C. |

## Prompts y cadenas observadas

La sección siguiente reproduce el [respaldo determinista](quality-runs/rag-search-2026-12-12-agent-plan/respaldo-validado.jsonl) de una revisión intermedia. Las cadenas partieron del tema validado de cada turno histórico y no son salidas nuevas del modelo. Las pruebas de recuperación se ejecutaron sobre el [subconjunto registrado](quality-runs/rag-search-2026-12-12-agent-plan/respaldo-recuperacion.jsonl), que corresponde a un respaldo anterior.

El [registro parcial de plataforma](quality-runs/rag-search-2026-12-12-agent-plan/respaldo-plataformas.jsonl) incluye los 43 turnos renderizados antes de interrumpir esa comprobación; las plataformas se tomaron de la corrida histórica.

<details>
<summary>Prompts y cadenas del diagnóstico previo de respaldo</summary>

### CASE-001

**Prompt:** Dieta mediterránea y prevención cardiovascular en adultos mayores.

- **generica / precisa:** `"dieta mediterránea" AND "prevención cardiovascular" AND "adultos mayores"`
- **generica / amplia:** `"dieta mediterránea" AND "prevención cardiovascular" AND ("adultos mayores" OR "personas mayores" OR ancianos)`

### CASE-002

**Prompt:** Inteligencia artificial en diagnóstico por imagen de cáncer de mama.

- **generica / precisa:** `"inteligencia artificial" AND "diagnóstico por imagen" AND "cáncer de mama"`
- **generica / amplia:** `"inteligencia artificial" AND ("diagnóstico por imagen" OR "diagnóstico por imágenes") AND ("cáncer de mama" OR "neoplasias de la mama")`
- **generica / ingles:** `"artificial intelligence" AND "diagnostic imaging" AND ("breast neoplasms" OR "breast cancer")`
- **generica / bilingue:** `("inteligencia artificial" OR "artificial intelligence") AND ("diagnóstico por imagen" OR "diagnostic imaging" OR "diagnóstico por imágenes") AND ("cáncer de mama" OR "breast neoplasms" OR "neoplasias de la mama" OR "breast cancer")`

### CASE-003

**Prompt:** Determinantes sociales de la salud mental en adolescentes latinoamericanos.

- **generica / precisa:** `"determinantes sociales" AND "salud mental" AND adolescentes AND "América Latina"`
- **generica / amplia:** `"determinantes sociales" AND "salud mental" AND adolescentes AND ("América Latina" OR Latinoamérica)`
- **generica / ingles:** `"social determinants" AND "mental health" AND (teenagers OR adolescents) AND "Latin America"`
- **generica / bilingue:** `("determinantes sociales" OR "social determinants") AND ("salud mental" OR "mental health") AND (adolescentes OR teenagers OR adolescents) AND ("América Latina" OR "Latin America" OR Latinoamérica)`

### CASE-004

**Prompt:** COVID-19 y atención primaria en Brasil, en español o portugués.

- **generica / precisa:** `COVID-19 AND "atención primaria" AND Brasil`
- **generica / amplia:** `(COVID-19 OR COVID) AND ("atención primaria" OR "atención primaria de salud") AND Brasil`
- **generica / ingles:** `(COVID OR COVID-19) AND ("primary health care" OR "primary care") AND Brazil`
- **generica / portugues:** `(COVID OR COVID-19) AND ("atenção básica" OR "atenção primária") AND Brasil`
- **generica / bilingue:** `(COVID-19 OR COVID) AND ("atención primaria" OR "primary health care" OR "atención primaria de salud" OR "primary care") AND (Brasil OR Brazil)`

### CASE-005

**Prompt:** Resistencia antimicrobiana en infecciones hospitalarias.

- **generica / precisa:** `"resistencia antimicrobiana" AND "infecciones hospitalarias"`

### CASE-006

**Prompt:** Control de drones autónomos en entornos urbanos.

- **generica / precisa:** `"control de drones autónomos" AND "entornos urbanos"`

### CASE-007

**Prompt:** Eficiencia energética en centros de datos con refrigeración líquida.

- **generica / precisa:** `"eficiencia energética" AND centros AND datos AND refrigeración AND líquida`

### CASE-008

**Prompt:** Baterías de estado sólido con alta conductividad iónica.

- **generica / precisa:** `baterías AND estado AND sólido AND alta AND conductividad AND iónica`
- **generica / amplia:** `baterías AND (estado OR "estado nación" OR "estado soberano") AND sólido AND alta AND conductividad AND iónica`

### CASE-009

**Prompt:** Gemelos digitales en fabricación inteligente e Industria 4.0.

- **generica / precisa:** `"gemelos digitales" AND "fabricación inteligente" AND "industria 4.0"`

### CASE-010

**Prompt:** Análisis de ciclo de vida de paneles solares fotovoltaicos.

- **generica / precisa:** `análisis AND "ciclo de vida" AND paneles AND solares AND fotovoltaicos`

### CASE-011

**Prompt:** Redes sociales y polarización política en jóvenes.

- **generica / precisa:** `"redes sociales" AND "polarización política" AND jóvenes`

### CASE-012

**Prompt:** Memoria histórica y posconflicto en Colombia.

- **generica / precisa:** `"memoria histórica" AND posconflicto AND colombia`

### CASE-013

**Prompt:** Representación de la mujer en la literatura latinoamericana del siglo XX.

- **generica / precisa:** `representación AND mujer AND "literatura latinoamericana" AND siglo AND XX`
- **generica / amplia:** `representación AND mujer AND ("literatura latinoamericana" OR "literatura hispanoamericana" OR "literatura iberoamericana" OR "literatura sudamericana") AND siglo AND XX`

### CASE-014

**Prompt:** Gentrificación y cohesión social en barrios históricos.

- **generica / precisa:** `gentrificación AND "cohesión social" AND "barrios históricos"`

### CASE-015

**Prompt:** Ética de la inteligencia artificial desde la filosofía.

- **generica / precisa:** `ética AND "inteligencia artificial" AND filosofía`
- **generica / ingles:** `ethics AND "artificial intelligence" AND philosophy`
- **generica / bilingue:** `(ética OR ethics) AND ("inteligencia artificial" OR "artificial intelligence") AND (filosofía OR philosophy)`

### CASE-016

**Prompt:** Inversión extranjera directa y emprendimiento local en economías emergentes.

- **generica / precisa:** `"inversión extranjera directa" AND "emprendimiento local" AND "economías emergentes"`

### CASE-017

**Prompt:** Diversidad de género en consejos y rendimiento financiero.

- **generica / precisa:** `"diversidad de género" AND "consejos de administración" AND "rendimiento financiero"`
- **generica / amplia:** `"diversidad de género" AND ("consejos de administración" OR "juntas directivas") AND "rendimiento financiero"`

### CASE-018

**Prompt:** Comportamiento del consumidor y confianza en el comercio electrónico.

- **generica / precisa:** `"comportamiento del consumidor" AND confianza AND "comercio electrónico"`
- **generica / amplia:** `"comportamiento del consumidor" AND confianza AND ("comercio electrónico" OR "comercio en línea")`

### CASE-019

**Prompt:** Finanzas descentralizadas e inclusión financiera.

- **generica / precisa:** `"finanzas descentralizadas" AND "inclusión financiera"`

### CASE-020

**Prompt:** Marketing digital en pymes con estudio de caso.

- **generica / precisa:** `"marketing digital" AND pymes AND "estudio de caso"`

### CASE-021

**Prompt:** Cambio climático y biodiversidad en arrecifes de coral.

- **generica / precisa:** `"cambio climático" AND biodiversidad AND "arrecifes de coral"`

### CASE-022

**Prompt:** Remediación de suelos con metales pesados mediante plantas hiperacumuladoras.

- **generica / precisa:** `remediación AND suelos AND metales AND pesados AND "plantas hiperacumuladoras"`

### CASE-023

**Prompt:** Conservación de la Amazonía y servicios ecosistémicos.

- **generica / precisa:** `conservación AND Amazonía AND "servicios ecosistémicos"`

### CASE-024

**Prompt:** Microplásticos como vectores de contaminantes en agua dulce.

- **generica / precisa:** `microplásticos AND vectores AND contaminantes AND "agua dulce"`

### CASE-025

**Prompt:** Agricultura regenerativa y salud del suelo.

- **generica / precisa:** `"agricultura regenerativa" AND "salud del suelo"`

### CASE-026

**Prompt:** Superconductores de alta temperatura.

- **generica / precisa:** `"superconductores de alta temperatura"`

### CASE-027

**Prompt:** Materia oscura y física de partículas.

- **generica / precisa:** `"materia oscura" AND "física de partículas"`

### CASE-028

**Prompt:** Plegamiento de proteínas y enfermedades neurodegenerativas.

- **generica / precisa:** `"plegamiento de proteínas" AND "enfermedades neurodegenerativas"`

### CASE-029

**Prompt:** Realidad aumentada en arte interactivo.

- **generica / precisa:** `"realidad aumentada" AND "arte interactivo"`

### CASE-030

**Prompt:** Diseño centrado en el usuario en videojuegos educativos.

- **generica / precisa:** `"diseño centrado" AND usuario AND "videojuegos educativos"`

### REV-010

**Prompt:** Investiga sobre la educación

- **generica / precisa:** `educación`
- **generica / ingles:** `education`
- **generica / bilingue:** `(educación OR education)`

### REV-011

**Prompt:** Quiero saber sobre enfermedades

- **generica / precisa:** `enfermedades`

### REV-012

**Prompt:** El impacto de la tecnología en la sociedad

- **generica / precisa:** `tecnología AND sociedad`

### REV-013

**Prompt:** Los efectos del estrés en las personas

- **generica / precisa:** `estrés`
- **generica / amplia:** `(estrés OR "estrés mental")`
- **generica / ingles:** `"mental stress"`
- **generica / bilingue:** `(estrés OR "mental stress" OR "estrés mental")`

### REV-014

**Prompt:** Recomiéndame artículos científicos sobre el cambio climático

- **generica / precisa:** `"cambio climático"`
- **generica / ingles:** `"climate change"`
- **generica / bilingue:** `("cambio climático" OR "climate change")`

### REV-015

**Prompt:** ¿Qué bases de datos tienen información sobre energías renovables?

- **generica / precisa:** `"energías renovables"`

### REV-016

**Prompt:** Busco revistas académicas que hablen sobre enfermedades cardiovasculares

- **generica / precisa:** `"enfermedades cardiovasculares"`

### REV-017

**Prompt:** Necesito encontrar documentos científicos sobre el uso de la inteligencia artificial en medicina

- **generica / precisa:** `"inteligencia artificial" AND medicina`

### REV-018

**Prompt:** ¿En qué repositorios puedo consultar investigaciones sobre seguridad informática?

- **generica / precisa:** `"seguridad informática"`

### REV-019

**Prompt:** Quiero artículos indexados en Scopus y Web of Science sobre robótica educativa

- **Scopus / precisa:** `TITLE-ABS-KEY("robótica educativa")`
- **Scopus / ingles:** `TITLE-ABS-KEY("educational robotics")`
- **Web of Science / precisa:** `TS=("robótica educativa")`
- **Web of Science / ingles:** `TS=("educational robotics")`
- **generica / precisa:** `"robótica educativa"`
- **generica / ingles:** `"educational robotics"`
- **generica / bilingue:** `("robótica educativa" OR "educational robotics")`

### REV-020

**Prompt:** Investiga cuáles son las causas de la deserción universitaria

- **generica / precisa:** `"deserción universitaria"`

### REV-021

**Prompt:** Explícame qué relación existe entre la alimentación y la salud mental

- **generica / precisa:** `alimentación AND "salud mental"`

### REV-022

**Prompt:** Quisiera conocer más acerca de los conflictos sociales

- **generica / precisa:** `"conflictos sociales"`

### REV-023

**Prompt:** Ayúdame a encontrar información sobre la evolución del aprendizaje automático

- **generica / precisa:** `"evolución del aprendizaje automático"`
- **generica / amplia:** `("evolución del aprendizaje automático" OR "evolución del machine learning")`

### REV-024

**Prompt:** Dame fuentes confiables para estudiar la biodiversidad marina

- **generica / precisa:** `"biodiversidad marina"`
- **generica / ingles:** `"marine biodiversity"`
- **generica / bilingue:** `("biodiversidad marina" OR "marine biodiversity")`

### REV-025

**Prompt:** Necesito una buena búsqueda académica para encontrar información sobre la ansiedad en adolescentes

- **generica / precisa:** `ansiedad AND adolescentes`

### REV-026

**Prompt:** Quiero investigar el tema de los videojuegos, preferiblemente en artículos de acceso abierto

- **generica / precisa:** `videojuegos`

### REV-027

**Prompt:** Estoy haciendo una tesis y necesito investigar los efectos de la migración en la economía

- **generica / precisa:** `migración AND economía`
- **generica / amplia:** `(migración OR "migración internacional") AND economía`

### REV-028

**Prompt:** Necesito papers relacionados con el impacto de las redes sociales en la autoestima

- **generica / precisa:** `"redes sociales" AND autoestima`

### REV-029

**Prompt:** Para un trabajo universitario, quiero conocer los avances en nanotecnología

- **generica / precisa:** `nanotecnología`
- **generica / ingles:** `nanotechnology`
- **generica / bilingue:** `(nanotecnología OR nanotechnology)`

### REV-030

**Prompt:** Quiero buscar información científica y actualizada sobre la resistencia bacteriana

- **generica / precisa:** `"resistencia bacteriana"`

### REV-031

**Prompt:** La relación entre la inteligencia artificial, la educación y el rendimiento académico

- **generica / precisa:** `"inteligencia artificial" AND educación AND "rendimiento académico"`
- **generica / amplia:** `"inteligencia artificial" AND educación AND ("rendimiento académico" OR "rendimiento escolar" OR "rendimiento del estudiante" OR "rendimiento estudiantil")`
- **generica / ingles:** `"artificial intelligence" AND education AND "academic achievement"`
- **generica / bilingue:** `("inteligencia artificial" OR "artificial intelligence") AND (educación OR education) AND ("rendimiento académico" OR "academic achievement" OR "rendimiento escolar" OR "rendimiento del estudiante" OR "rendimiento estudiantil")`

### REV-032

**Prompt:** Cómo afecta la deforestación a la biodiversidad y al cambio climático

- **generica / precisa:** `deforestación AND biodiversidad AND "cambio climático"`
- **generica / ingles:** `deforestation AND biodiversity AND "climate change"`
- **generica / bilingue:** `(deforestación OR deforestation) AND (biodiversidad OR biodiversity) AND ("cambio climático" OR "climate change")`

### REV-033

**Prompt:** El uso de microorganismos para tratar aguas residuales industriales

- **generica / precisa:** `microorganismos AND "tratamiento de aguas residuales" AND industriales`
- **generica / amplia:** `microorganismos AND ("tratamiento de aguas residuales" OR "tratamiento de agua residual" OR "tratamiento de desechos" OR "tratamiento de basuras" OR "tratamiento de residuos") AND industriales`

### REV-034

**Prompt:** La influencia de la cultura organizacional en la productividad de los empleados

- **generica / precisa:** `"cultura organizacional" AND productividad AND empleados`
- **generica / amplia:** `("cultura organizacional" OR "cultura del trabajo" OR "cultura de empresa") AND productividad AND empleados`

### REV-035

**Prompt:** Ciberseguridad, protección de datos y privacidad en aplicaciones móviles

- **generica / precisa:** `ciberseguridad AND "protección de datos" AND privacidad AND "aplicaciones móviles"`

### REV-036

**Prompt:** Los efectos psicológicos, sociales y económicos del desempleo juvenil

- **generica / precisa:** `"desempleo juvenil"`

### REV-037

**Prompt:** Quiero investigar sobre inteligencia artificial en educación, pero no sobre programación

- **generica / precisa:** `"inteligencia artificial" AND educación AND NOT programación`

### REV-038

**Prompt:** Estudios sobre cáncer de mama en mujeres jóvenes, especialmente en América Latina

- **generica / precisa:** `"cáncer de mama" AND "mujeres jóvenes" AND "América Latina"`
- **generica / amplia:** `("cáncer de mama" OR "neoplasias de la mama") AND "mujeres jóvenes" AND ("América Latina" OR Latinoamérica)`
- **generica / ingles:** `("breast neoplasms" OR "breast cancer") AND "young women" AND "Latin America"`
- **generica / bilingue:** `("cáncer de mama" OR "breast neoplasms" OR "neoplasias de la mama" OR "breast cancer") AND ("mujeres jóvenes" OR "young women") AND ("América Latina" OR "Latin America" OR Latinoamérica)`

### REV-039

**Prompt:** Investigar sobre energías renovables desde una perspectiva económica y no ambiental

- **generica / precisa:** `"energías renovables" AND economía`

### REV-040

**Prompt:** El impacto de las redes sociales en la salud mental de adolescentes entre 13 y 18 años

- **generica / precisa:** `"redes sociales" AND "salud mental" AND adolescentes`

### REV-041

**Prompt:** Quiero estudiar los efectos de la contaminación del aire en niños, excluyendo los efectos en adultos

- **generica / precisa:** `"contaminación del aire" AND niños`

### REV-042

**Prompt:** Investigaciones sobre aprendizaje automático aplicado al diagnóstico médico, especialmente en radiología

- **generica / precisa:** `"aprendizaje automático" AND "diagnóstico médico" AND radiología`
- **generica / amplia:** `("aprendizaje automático" OR "aprendizaje de máquina" OR "machine learning") AND "diagnóstico médico" AND radiología`
- **generica / ingles:** `"machine learning" AND "medical diagnosis" AND radiology`
- **generica / bilingue:** `("aprendizaje automático" OR "machine learning" OR "aprendizaje de máquina") AND ("diagnóstico médico" OR "medical diagnosis") AND (radiología OR radiology)`

### REV-045

**Prompt:** La IA y sus efectos en los niños

- **generica / precisa:** `"IA los niños"`

### REV-046

**Prompt:** Investigaciones sobre el calentamiento global y sus concecuencias

- **generica / precisa:** `"calentamiento global"`
- **generica / amplia:** `("calentamiento global" OR "calentamiento de la tierra")`
- **generica / ingles:** `"global warming"`
- **generica / bilingue:** `("calentamiento global" OR "global warming" OR "calentamiento de la tierra")`

### REV-047

**Prompt:** Como afecta el uso del celu a los estudiantes

- **generica / precisa:** `"teléfono móvil" AND estudiantes`
- **generica / amplia:** `("teléfono móvil" OR "teléfono inteligente") AND estudiantes`

### REV-048

**Prompt:** Machine learning aplicado a la detección de fraudes financieros

- **generica / precisa:** `"machine learning" AND detección AND "fraudes financieros"`
- **generica / amplia:** `("machine learning" OR "aprendizaje automático" OR "aprendizaje de máquina") AND detección AND ("fraudes financieros" OR "fraude financiero")`
- **generica / ingles:** `"machine learning" AND detection AND "financial fraud"`
- **generica / bilingue:** `("machine learning" OR "aprendizaje automático" OR "aprendizaje de máquina") AND (detección OR detection) AND ("fraudes financieros" OR "financial fraud" OR "fraude financiero")`

### REV-049

**Prompt:** El impacto de las fake news en la opinión pública

- **generica / precisa:** `"fake news" AND "opinión pública"`

### REV-051

**Prompt:** Busca información sobre inteligencia artificial en SciELO, pero que sean investigaciones sobre educación

- **SciELO / precisa:** `"inteligencia artificial" AND educación`
- **SciELO / ingles:** `"artificial intelligence" AND education`
- **generica / precisa:** `"inteligencia artificial" AND educación`
- **generica / ingles:** `"artificial intelligence" AND education`
- **generica / bilingue:** `("inteligencia artificial" OR "artificial intelligence") AND (educación OR education)`

### REV-054

**Prompt:** Quiero una búsqueda sobre los efectos negativos y positivos de la energía nuclear

- **generica / precisa:** `"energía nuclear"`
- **generica / amplia:** `("energía nuclear" OR "energía atómica")`
- **generica / ingles:** `"nuclear energy"`
- **generica / bilingue:** `("energía nuclear" OR "nuclear energy" OR "energía atómica")`

### REV-055

**Prompt:** Estudios sobre inteligencia artificial en la educación. Que no sean sobre ChatGPT

- **generica / precisa:** `"inteligencia artificial" AND educación AND NOT ChatGPT`

### REV-056

**Prompt:** La relación entre el sueño y la memoria, especialmente en estudiantes universitarios, usando investigaciones de los últimos años

- **generica / precisa:** `sueño AND memoria AND "estudiantes universitarios"`
- **generica / ingles:** `sleep AND memory AND ("college students" OR "university students")`
- **generica / bilingue:** `(sueño OR sleep) AND (memoria OR memory) AND ("estudiantes universitarios" OR "college students" OR "university students")`

</details>

## Todos los prompts y cadenas de la corrida completa en Modal

<details>
<summary>Ver los 79 casos y sus cadenas</summary>

### CASE-001 · `ok`

**Prompt:** Dieta mediterránea y prevención cardiovascular en adultos mayores.

- **generica / precisa:** `"Dieta mediterránea" AND "prevención cardiovascular" AND "adultos mayores"`
- **generica / amplia:** `"Dieta mediterránea" AND "prevención cardiovascular" AND ("adultos mayores" OR "personas mayores" OR ancianos)`
- **generica / ingles:** `"Mediterranean diet" AND "cardiovascular prevention" AND (elderly OR "older adults")`
- **generica / bilingue:** `("Dieta mediterránea" OR "Mediterranean diet") AND ("prevención cardiovascular" OR "cardiovascular prevention") AND ("adultos mayores" OR elderly OR "personas mayores" OR ancianos OR "older adults")`

### CASE-002 · `ok`

**Prompt:** Inteligencia artificial en diagnóstico por imagen de cáncer de mama.

- **generica / precisa:** `"inteligencia artificial" AND "diagnóstico por imagen" AND "cáncer de mama"`
- **generica / amplia:** `"inteligencia artificial" AND ("diagnóstico por imagen" OR "diagnóstico por imágenes") AND ("cáncer de mama" OR "neoplasias de la mama")`
- **generica / ingles:** `"artificial intelligence" AND "diagnostic imaging" AND ("breast neoplasms" OR "breast cancer")`
- **generica / bilingue:** `("inteligencia artificial" OR "artificial intelligence") AND ("diagnóstico por imagen" OR "diagnostic imaging" OR "diagnóstico por imágenes") AND ("cáncer de mama" OR "breast neoplasms" OR "neoplasias de la mama" OR "breast cancer")`

### CASE-003 · `ok`

**Prompt:** Determinantes sociales de la salud mental en adolescentes latinoamericanos.

- **generica / precisa:** `"determinantes sociales" AND "salud mental" AND adolescentes AND "América Latina"`
- **generica / amplia:** `"determinantes sociales" AND "salud mental" AND adolescentes AND ("América Latina" OR Latinoamérica)`
- **generica / ingles:** `"social determinants" AND "mental health" AND (teenagers OR adolescents) AND "Latin America"`
- **generica / bilingue:** `("determinantes sociales" OR "social determinants") AND ("salud mental" OR "mental health") AND (adolescentes OR teenagers OR adolescents) AND ("América Latina" OR "Latin America" OR Latinoamérica)`

### CASE-004 · `ok`

**Prompt:** COVID-19 y atención primaria en Brasil, en español o portugués.

- **generica / precisa:** `COVID-19 AND "atención primaria" AND Brasil`
- **generica / amplia:** `(COVID-19 OR COVID) AND ("atención primaria" OR "atención primaria de salud") AND Brasil`
- **generica / portugues:** `(COVID OR COVID-19) AND ("atenção básica" OR "atenção primária") AND Brasil`
- **generica / bilingue:** `(COVID-19 OR COVID) AND ("atención primaria" OR "atenção básica" OR "atención primaria de salud" OR "atenção primária") AND Brasil`

### CASE-005 · `ok`

**Prompt:** Resistencia antimicrobiana en infecciones hospitalarias.

- **generica / precisa:** `"resistencia antimicrobiana" AND "infecciones hospitalarias"`

### CASE-006 · `ok`

**Prompt:** Control de drones autónomos en entornos urbanos.

- **generica / precisa:** `"Control de drones autónomos" AND "entornos urbanos"`
- **doaj / precisa:** `"Control de drones autónomos" AND "entornos urbanos"`

### CASE-007 · `ok`

**Prompt:** Eficiencia energética en centros de datos con refrigeración líquida.

- **generica / precisa:** `"eficiencia energética" AND centros AND datos AND refrigeración AND líquida`
- **doaj / precisa:** `"eficiencia energética" AND centros AND datos AND refrigeración AND líquida`

### CASE-008 · `ok`

**Prompt:** Baterías de estado sólido con alta conductividad iónica.

- **generica / precisa:** `"Baterías de estado sólido" AND "alta conductividad iónica"`
- **doaj / precisa:** `"Baterías de estado sólido" AND "alta conductividad iónica"`

### CASE-009 · `ok`

**Prompt:** Gemelos digitales en fabricación inteligente e Industria 4.0.

- **generica / precisa:** `"gemelos digitales" AND "fabricación inteligente" AND "industria 4.0"`
- **doaj / precisa:** `"gemelos digitales" AND "fabricación inteligente" AND "industria 4.0"`

### CASE-010 · `ok`

**Prompt:** Análisis de ciclo de vida de paneles solares fotovoltaicos.

- **generica / precisa:** `análisis AND "ciclo de vida" AND paneles AND solares AND fotovoltaicos`
- **doaj / precisa:** `análisis AND "ciclo de vida" AND paneles AND solares AND fotovoltaicos`

### CASE-011 · `ok`

**Prompt:** Redes sociales y polarización política en jóvenes.

- **generica / precisa:** `"Redes sociales" AND "polarización política" AND jóvenes`

### CASE-012 · `ok`

**Prompt:** Memoria histórica y posconflicto en Colombia.

- **generica / precisa:** `"Memoria histórica" AND posconflicto AND colombia`

### CASE-013 · `ok`

**Prompt:** Representación de la mujer en la literatura latinoamericana del siglo XX.

- **generica / precisa:** `"Representación de la mujer" AND "literatura latinoamericana" AND "siglo XX"`
- **generica / amplia:** `"Representación de la mujer" AND ("literatura latinoamericana" OR "literatura hispanoamericana" OR "literatura iberoamericana" OR "literatura sudamericana") AND "siglo XX"`
- **generica / bilingue:** `"Representación de la mujer" AND ("literatura latinoamericana" OR "latin American literature" OR "literatura hispanoamericana" OR "literatura iberoamericana" OR "literatura sudamericana") AND "siglo XX"`

### CASE-014 · `ok`

**Prompt:** Gentrificación y cohesión social en barrios históricos.

- **generica / precisa:** `Gentrificación AND "cohesión social" AND "barrios históricos"`

### CASE-015 · `ok`

**Prompt:** Ética de la inteligencia artificial desde la filosofía.

- **generica / precisa:** `ética AND "inteligencia artificial" AND filosofía`
- **generica / ingles:** `ethics AND "artificial intelligence" AND philosophy`
- **generica / bilingue:** `(ética OR ethics) AND ("inteligencia artificial" OR "artificial intelligence") AND (filosofía OR philosophy)`

### CASE-016 · `ok`

**Prompt:** Inversión extranjera directa y emprendimiento local en economías emergentes.

- **generica / precisa:** `"Inversión extranjera directa" AND "emprendimiento local" AND "economías emergentes"`
- **generica / amplia:** `("Inversión extranjera directa" OR "inversión directa extranjera") AND "emprendimiento local" AND "economías emergentes"`
- **doaj / precisa:** `"Inversión extranjera directa" AND "emprendimiento local" AND "economías emergentes"`
- **doaj / amplia:** `("Inversión extranjera directa" OR "inversión directa extranjera") AND "emprendimiento local" AND "economías emergentes"`

### CASE-017 · `ok`

**Prompt:** Diversidad de género en consejos y rendimiento financiero.

- **generica / precisa:** `"diversidad de género" AND "consejos de administración" AND "rendimiento financiero"`
- **generica / amplia:** `"diversidad de género" AND ("consejos de administración" OR "juntas directivas") AND ("rendimiento financiero" OR "desempeño financiero")`
- **generica / ingles:** `"gender diversity" AND ("corporate boards" OR "boards of directors") AND "financial performance"`
- **generica / bilingue:** `("diversidad de género" OR "gender diversity") AND ("consejos de administración" OR "corporate boards" OR "juntas directivas" OR "boards of directors") AND ("rendimiento financiero" OR "financial performance" OR "desempeño financiero")`
- **doaj / precisa:** `"diversidad de género" AND "consejos de administración" AND "rendimiento financiero"`
- **doaj / amplia:** `"diversidad de género" AND ("consejos de administración" OR "juntas directivas") AND ("rendimiento financiero" OR "desempeño financiero")`
- **doaj / ingles:** `"gender diversity" AND ("corporate boards" OR "boards of directors") AND "financial performance"`

### CASE-018 · `ok`

**Prompt:** Comportamiento del consumidor y confianza en el comercio electrónico.

- **generica / precisa:** `"Comportamiento del consumidor" AND confianza AND "comercio electrónico"`
- **generica / amplia:** `"Comportamiento del consumidor" AND confianza AND ("comercio electrónico" OR "comercio en línea")`
- **doaj / precisa:** `"Comportamiento del consumidor" AND confianza AND "comercio electrónico"`
- **doaj / amplia:** `"Comportamiento del consumidor" AND confianza AND ("comercio electrónico" OR "comercio en línea")`

### CASE-019 · `ok`

**Prompt:** Finanzas descentralizadas e inclusión financiera.

- **generica / precisa:** `"finanzas descentralizadas" AND "inclusión financiera"`
- **doaj / precisa:** `"finanzas descentralizadas" AND "inclusión financiera"`

### CASE-020 · `ok`

**Prompt:** Marketing digital en pymes con estudio de caso.

- **generica / precisa:** `"Marketing digital" AND pymes AND "estudio de caso"`
- **doaj / precisa:** `"Marketing digital" AND pymes AND "estudio de caso"`

### CASE-021 · `ok`

**Prompt:** Cambio climático y biodiversidad en arrecifes de coral.

- **generica / precisa:** `"cambio climático" AND biodiversidad AND "arrecifes de coral"`
- **doaj / precisa:** `"cambio climático" AND biodiversidad AND "arrecifes de coral"`

### CASE-022 · `ok`

**Prompt:** Remediación de suelos con metales pesados mediante plantas hiperacumuladoras.

- **generica / precisa:** `remediación AND suelos AND metales AND pesados AND "plantas hiperacumuladoras"`
- **doaj / precisa:** `remediación AND suelos AND metales AND pesados AND "plantas hiperacumuladoras"`

### CASE-023 · `ok`

**Prompt:** Conservación de la Amazonía y servicios ecosistémicos.

- **generica / precisa:** `"Conservación de la Amazonía" AND "servicios ecosistémicos"`
- **generica / ingles:** `"amazonia conservation" AND "ecosystem services"`
- **generica / bilingue:** `("Conservación de la Amazonía" OR "amazonia conservation") AND ("servicios ecosistémicos" OR "ecosystem services")`
- **doaj / precisa:** `"Conservación de la Amazonía" AND "servicios ecosistémicos"`
- **doaj / ingles:** `"amazonia conservation" AND "ecosystem services"`

### CASE-024 · `ok`

**Prompt:** Microplásticos como vectores de contaminantes en agua dulce.

- **generica / precisa:** `Microplásticos AND "vectores de contaminantes" AND "agua dulce"`
- **doaj / precisa:** `Microplásticos AND "vectores de contaminantes" AND "agua dulce"`

### CASE-025 · `ok`

**Prompt:** Agricultura regenerativa y salud del suelo.

- **generica / precisa:** `"Agricultura regenerativa" AND "salud del suelo"`

### CASE-026 · `ok`

**Prompt:** Superconductores de alta temperatura.

- **generica / precisa:** `"Superconductores de alta temperatura"`
- **generica / ingles:** `"high-temperature superconductors"`
- **generica / bilingue:** `("Superconductores de alta temperatura" OR "high-temperature superconductors")`
- **doaj / precisa:** `"Superconductores de alta temperatura"`
- **doaj / ingles:** `"high-temperature superconductors"`

### CASE-027 · `ok`

**Prompt:** Materia oscura y física de partículas.

- **generica / precisa:** `"Materia oscura" AND "física de partículas"`
- **generica / ingles:** `"dark matter" AND "particle physics"`
- **generica / bilingue:** `("Materia oscura" OR "dark matter") AND ("física de partículas" OR "particle physics")`

### CASE-028 · `ok`

**Prompt:** Plegamiento de proteínas y enfermedades neurodegenerativas.

- **generica / precisa:** `"Plegamiento de proteínas" AND "enfermedades neurodegenerativas"`
- **generica / amplia:** `("Plegamiento de proteínas" OR "plegamiento proteico") AND "enfermedades neurodegenerativas"`
- **generica / ingles:** `"protein folding" AND "neurodegenerative diseases"`
- **generica / bilingue:** `("Plegamiento de proteínas" OR "protein folding" OR "plegamiento proteico") AND ("enfermedades neurodegenerativas" OR "neurodegenerative diseases")`

### CASE-029 · `ok`

**Prompt:** Realidad aumentada en arte interactivo.

- **generica / precisa:** `"realidad aumentada" AND "arte interactivo"`
- **doaj / precisa:** `"realidad aumentada" AND "arte interactivo"`

### CASE-030 · `ok`

**Prompt:** Diseño centrado en el usuario en videojuegos educativos.

- **generica / precisa:** `"videojuegos educativos" AND "diseño centrado" AND usuario`

### REV-008 · `informacion_insuficiente`

**Prompt:** Quiero investigar sobre el agua

¿A cuál de estos enfoques se refiere: contaminación del agua; escasez de agua; tratamiento del agua?

### REV-009 · `ok`

**Prompt:** Necesito información sobre la contaminación

- **generica / precisa:** `contaminación`
- **generica / amplia:** `(contaminación OR "contaminación ambiental" OR "contaminación medioambiental")`
- **generica / ingles:** `pollution`
- **generica / bilingue:** `(contaminación OR pollution OR "contaminación ambiental" OR "contaminación medioambiental")`

### REV-010 · `ok`

**Prompt:** Investiga sobre la educación

- **generica / precisa:** `educación`
- **generica / ingles:** `education`
- **generica / bilingue:** `(educación OR education)`

### REV-011 · `ok`

**Prompt:** Quiero saber sobre enfermedades

- **generica / precisa:** `enfermedades`

### REV-012 · `ok`

**Prompt:** El impacto de la tecnología en la sociedad

- **generica / precisa:** `"tecnología en la sociedad"`

### REV-013 · `ok`

**Prompt:** Los efectos del estrés en las personas

- **generica / precisa:** `"estrés en las personas"`

### REV-014 · `ok`

**Prompt:** Recomiéndame artículos científicos sobre el cambio climático

- **generica / precisa:** `"cambio climático"`
- **generica / ingles:** `"climate change"`
- **generica / bilingue:** `("cambio climático" OR "climate change")`

### REV-015 · `ok`

**Prompt:** ¿Qué bases de datos tienen información sobre energías renovables?

- **generica / precisa:** `"energías renovables"`

### REV-016 · `ok`

**Prompt:** Busco revistas académicas que hablen sobre enfermedades cardiovasculares

- **generica / precisa:** `"enfermedades cardiovasculares"`
- **generica / ingles:** `"cardiovascular diseases"`
- **generica / bilingue:** `("enfermedades cardiovasculares" OR "cardiovascular diseases")`

### REV-017 · `ok`

**Prompt:** Necesito encontrar documentos científicos sobre el uso de la inteligencia artificial en medicina

- **generica / precisa:** `"inteligencia artificial en medicina"`

### REV-018 · `ok`

**Prompt:** ¿En qué repositorios puedo consultar investigaciones sobre seguridad informática?

- **generica / precisa:** `"seguridad informática"`
- **generica / amplia:** `("seguridad informática" OR ciberseguridad)`

### REV-019 · `ok`

**Prompt:** Quiero artículos indexados en Scopus y Web of Science sobre robótica educativa

- **Scopus / precisa:** `TITLE-ABS-KEY("robótica educativa")`
- **Scopus / ingles:** `TITLE-ABS-KEY("educational robotics")`
- **Web of Science / precisa:** `TS=("robótica educativa")`
- **Web of Science / ingles:** `TS=("educational robotics")`
- **generica / precisa:** `"robótica educativa"`
- **generica / ingles:** `"educational robotics"`
- **generica / bilingue:** `("robótica educativa" OR "educational robotics")`

### REV-020 · `ok`

**Prompt:** Investiga cuáles son las causas de la deserción universitaria

- **generica / precisa:** `"deserción universitaria"`
- **generica / amplia:** `("deserción universitaria" OR "abandono universitario" OR "abandono de estudios universitarios")`
- **generica / ingles:** `("college dropout" OR "university dropout")`
- **generica / bilingue:** `("deserción universitaria" OR "college dropout" OR "abandono universitario" OR "abandono de estudios universitarios" OR "university dropout")`
- **doaj / precisa:** `"deserción universitaria"`
- **doaj / amplia:** `("deserción universitaria" OR "abandono universitario" OR "abandono de estudios universitarios")`
- **doaj / ingles:** `("college dropout" OR "university dropout")`

### REV-021 · `ok`

**Prompt:** Explícame qué relación existe entre la alimentación y la salud mental

- **generica / precisa:** `alimentación AND "salud mental"`

### REV-022 · `ok`

**Prompt:** Quisiera conocer más acerca de los conflictos sociales

- **generica / precisa:** `"conflictos sociales"`

### REV-023 · `ok`

**Prompt:** Ayúdame a encontrar información sobre la evolución del aprendizaje automático

- **generica / precisa:** `"evolución del aprendizaje automático"`
- **generica / amplia:** `("evolución del aprendizaje automático" OR "evolución del machine learning")`
- **generica / ingles:** `"evolution of machine learning"`
- **generica / bilingue:** `("evolución del aprendizaje automático" OR "evolution of machine learning" OR "evolución del machine learning")`
- **doaj / precisa:** `"evolución del aprendizaje automático"`
- **doaj / amplia:** `("evolución del aprendizaje automático" OR "evolución del machine learning")`
- **doaj / ingles:** `"evolution of machine learning"`

### REV-024 · `ok`

**Prompt:** Dame fuentes confiables para estudiar la biodiversidad marina

- **generica / precisa:** `"biodiversidad marina"`
- **generica / ingles:** `"marine biodiversity"`
- **generica / bilingue:** `("biodiversidad marina" OR "marine biodiversity")`

### REV-025 · `ok`

**Prompt:** Necesito una buena búsqueda académica para encontrar información sobre la ansiedad en adolescentes

- **generica / precisa:** `"ansiedad en adolescentes"`

### REV-026 · `ok`

**Prompt:** Quiero investigar el tema de los videojuegos, preferiblemente en artículos de acceso abierto

- **generica / precisa:** `videojuegos`

### REV-027 · `ok`

**Prompt:** Estoy haciendo una tesis y necesito investigar los efectos de la migración en la economía

- **generica / precisa:** `"migración en la economía"`
- **doaj / precisa:** `"migración en la economía"`

### REV-028 · `ok`

**Prompt:** Necesito papers relacionados con el impacto de las redes sociales en la autoestima

- **generica / precisa:** `"redes sociales" AND autoestima`

### REV-029 · `ok`

**Prompt:** Para un trabajo universitario, quiero conocer los avances en nanotecnología

- **generica / precisa:** `nanotecnología`
- **generica / ingles:** `nanotechnology`
- **generica / bilingue:** `(nanotecnología OR nanotechnology)`
- **doaj / precisa:** `nanotecnología`
- **doaj / ingles:** `nanotechnology`

### REV-030 · `ok`

**Prompt:** Quiero buscar información científica y actualizada sobre la resistencia bacteriana

- **generica / precisa:** `"resistencia bacteriana"`

### REV-031 · `ok`

**Prompt:** La relación entre la inteligencia artificial, la educación y el rendimiento académico

- **generica / precisa:** `"inteligencia artificial" AND educación AND "rendimiento académico"`
- **generica / amplia:** `"inteligencia artificial" AND educación AND ("rendimiento académico" OR "rendimiento escolar" OR "rendimiento del estudiante" OR "rendimiento estudiantil")`
- **generica / ingles:** `"artificial intelligence" AND education AND "academic achievement"`
- **generica / bilingue:** `("inteligencia artificial" OR "artificial intelligence") AND (educación OR education) AND ("rendimiento académico" OR "academic achievement" OR "rendimiento escolar" OR "rendimiento del estudiante" OR "rendimiento estudiantil")`

### REV-032 · `ok`

**Prompt:** Cómo afecta la deforestación a la biodiversidad y al cambio climático

- **generica / precisa:** `deforestación AND biodiversidad AND "cambio climático"`
- **generica / ingles:** `deforestation AND biodiversity AND "climate change"`
- **generica / bilingue:** `(deforestación OR deforestation) AND (biodiversidad OR biodiversity) AND ("cambio climático" OR "climate change")`
- **doaj / precisa:** `deforestación AND biodiversidad AND "cambio climático"`
- **doaj / ingles:** `deforestation AND biodiversity AND "climate change"`

### REV-033 · `ok`

**Prompt:** El uso de microorganismos para tratar aguas residuales industriales

- **generica / precisa:** `microorganismos AND "tratamiento de aguas residuales" AND industriales`
- **generica / amplia:** `microorganismos AND ("tratamiento de aguas residuales" OR "tratamiento de agua residual" OR "tratamiento de desechos" OR "tratamiento de basuras" OR "tratamiento de residuos") AND industriales`
- **doaj / precisa:** `microorganismos AND "tratamiento de aguas residuales" AND industriales`
- **doaj / amplia:** `microorganismos AND ("tratamiento de aguas residuales" OR "tratamiento de agua residual" OR "tratamiento de desechos" OR "tratamiento de basuras" OR "tratamiento de residuos") AND industriales`

### REV-034 · `ok`

**Prompt:** La influencia de la cultura organizacional en la productividad de los empleados

- **generica / precisa:** `"cultura organizacional" AND productividad AND empleados`
- **generica / amplia:** `("cultura organizacional" OR "cultura del trabajo" OR "cultura de empresa" OR "cultura de la organización") AND productividad AND empleados`
- **generica / ingles:** `("organizational culture" OR "culture of work") AND productivity AND employees`
- **generica / bilingue:** `("cultura organizacional" OR "organizational culture" OR "cultura del trabajo" OR "cultura de empresa" OR "cultura de la organización" OR "culture of work") AND (productividad OR productivity) AND (empleados OR employees)`

### REV-035 · `ok`

**Prompt:** Ciberseguridad, protección de datos y privacidad en aplicaciones móviles

- **generica / precisa:** `privacidad AND "aplicaciones móviles" AND ciberseguridad AND "protección de datos"`

### REV-036 · `ok`

**Prompt:** Los efectos psicológicos, sociales y económicos del desempleo juvenil

- **generica / precisa:** `"desempleo juvenil"`

### REV-037 · `ok`

**Prompt:** Quiero investigar sobre inteligencia artificial en educación, pero no sobre programación

- **generica / precisa:** `"inteligencia artificial en educación" AND NOT programación`

### REV-038 · `ok`

**Prompt:** Estudios sobre cáncer de mama en mujeres jóvenes, especialmente en América Latina

- **generica / precisa:** `"cáncer de mama" AND "mujeres jóvenes" AND "América Latina"`
- **generica / amplia:** `("cáncer de mama" OR "neoplasias de la mama") AND "mujeres jóvenes" AND ("América Latina" OR Latinoamérica)`
- **generica / ingles:** `("breast neoplasms" OR "breast cancer") AND "young women" AND "Latin America"`
- **generica / bilingue:** `("cáncer de mama" OR "breast neoplasms" OR "neoplasias de la mama" OR "breast cancer") AND ("mujeres jóvenes" OR "young women") AND ("América Latina" OR "Latin America" OR Latinoamérica)`

### REV-039 · `ok`

**Prompt:** Investigar sobre energías renovables desde una perspectiva económica y no ambiental

- **generica / precisa:** `"energías renovables" AND economía`
- **doaj / precisa:** `"energías renovables" AND economía`

### REV-040 · `ok`

**Prompt:** El impacto de las redes sociales en la salud mental de adolescentes entre 13 y 18 años

- **generica / precisa:** `"redes sociales" AND "salud mental" AND adolescentes`

### REV-041 · `ok`

**Prompt:** Quiero estudiar los efectos de la contaminación del aire en niños, excluyendo los efectos en adultos

- **generica / precisa:** `"contaminación del aire" AND niños`

### REV-042 · `ok`

**Prompt:** Investigaciones sobre aprendizaje automático aplicado al diagnóstico médico, especialmente en radiología

- **generica / precisa:** `"aprendizaje automático" AND "diagnóstico médico" AND radiología`
- **generica / amplia:** `("aprendizaje automático" OR "aprendizaje de máquina" OR "machine learning") AND "diagnóstico médico" AND radiología`
- **generica / ingles:** `"machine learning" AND "medical diagnosis" AND radiology`
- **generica / bilingue:** `("aprendizaje automático" OR "machine learning" OR "aprendizaje de máquina") AND ("diagnóstico médico" OR "medical diagnosis") AND (radiología OR radiology)`

### REV-043 · `informacion_insuficiente`

**Prompt:** Quiero investigar sobre bancos

¿A cuál de estos enfoques se refiere: bancos financieros; bancos de sangre; bancos de datos?

### REV-044 · `informacion_insuficiente`

**Prompt:** Estudios sobre jaguares

¿A cuál de estos enfoques se refiere: jaguares animales; vehículos Jaguar; equipos deportivos Jaguares?

### REV-045 · `ok`

**Prompt:** La IA y sus efectos en los niños

- **generica / precisa:** `"IA los niños"`

### REV-046 · `ok`

**Prompt:** Investigaciones sobre el calentamiento global y sus concecuencias

- **generica / precisa:** `"calentamiento global concecuencias"`
- **generica / amplia:** `("calentamiento global concecuencias" OR consecuencias)`
- **doaj / precisa:** `"calentamiento global concecuencias"`
- **doaj / amplia:** `("calentamiento global concecuencias" OR consecuencias)`

### REV-047 · `ok`

**Prompt:** Como afecta el uso del celu a los estudiantes

- **generica / precisa:** `"teléfono móvil" AND estudiantes`
- **generica / amplia:** `("teléfono móvil" OR "teléfono inteligente") AND estudiantes`

### REV-048 · `ok`

**Prompt:** Machine learning aplicado a la detección de fraudes financieros

- **generica / precisa:** `"machine learning" AND detección AND "fraudes financieros"`
- **generica / amplia:** `("machine learning" OR "aprendizaje automático" OR "aprendizaje de máquina") AND detección AND ("fraudes financieros" OR "fraude financiero")`
- **generica / ingles:** `"machine learning" AND detection AND "financial fraud"`
- **generica / bilingue:** `("machine learning" OR "aprendizaje automático" OR "aprendizaje de máquina") AND (detección OR detection) AND ("fraudes financieros" OR "financial fraud" OR "fraude financiero")`
- **doaj / precisa:** `"machine learning" AND detección AND "fraudes financieros"`
- **doaj / amplia:** `("machine learning" OR "aprendizaje automático" OR "aprendizaje de máquina") AND detección AND ("fraudes financieros" OR "fraude financiero")`
- **doaj / ingles:** `"machine learning" AND detection AND "financial fraud"`

### REV-049 · `ok`

**Prompt:** El impacto de las fake news en la opinión pública

- **generica / precisa:** `"fake news" AND "opinión pública"`
- **doaj / precisa:** `"fake news" AND "opinión pública"`

### REV-050 · `informacion_insuficiente`

**Prompt:** Necesito revistas científicas sobre algo relacionado con la ingeniería, todavía no tengo claro qué

¿Qué aspecto específico de la ingeniería te interesa investigar? Por ejemplo, ingeniería civil, electrónica, software, etc.

### REV-051 · `ok`

**Prompt:** Busca información sobre inteligencia artificial en SciELO, pero que sean investigaciones sobre educación

- **SciELO / precisa:** `"inteligencia artificial en educación"`
- **generica / precisa:** `"inteligencia artificial en educación"`

### REV-052 · `informacion_insuficiente`

**Prompt:** Quiero investigar los efectos de la música. No sé si desde la psicología o la medicina

¿Desde qué disciplina desea investigar los efectos de la música: psicología o medicina?

### REV-053 · `informacion_insuficiente`

**Prompt:** Necesito investigaciones sobre la inteligencia artificial, el machine learning y las redes neuronales, pero no sé si son lo mismo

¿Qué significa para usted que sean lo mismo o diferentes? ¿Está interesado en cómo se relacionan estos conceptos o en sus aplicaciones específicas?

### REV-054 · `ok`

**Prompt:** Quiero una búsqueda sobre los efectos negativos y positivos de la energía nuclear

- **generica / precisa:** `"energía nuclear"`
- **generica / amplia:** `("energía nuclear" OR "energía atómica")`
- **generica / ingles:** `"nuclear energy"`
- **generica / bilingue:** `("energía nuclear" OR "nuclear energy" OR "energía atómica")`

### REV-055 · `ok`

**Prompt:** Estudios sobre inteligencia artificial en la educación. Que no sean sobre ChatGPT

- **generica / precisa:** `"inteligencia artificial" AND educación AND NOT ChatGPT`
- **doaj / precisa:** `"inteligencia artificial" AND educación AND NOT (bibjson.title:ChatGPT OR abstract:ChatGPT)`

### REV-056 · `ok`

**Prompt:** La relación entre el sueño y la memoria, especialmente en estudiantes universitarios, usando investigaciones de los últimos años

- **generica / precisa:** `sueño AND memoria AND "estudiantes universitarios"`
- **generica / ingles:** `sleep AND memory AND ("college students" OR "university students")`
- **generica / bilingue:** `(sueño OR sleep) AND (memoria OR memory) AND ("estudiantes universitarios" OR "college students" OR "university students")`

</details>

## Prompts y cadenas de la primera muestra multilingüe en Modal

<details>
<summary>Ver los diez turnos de desarrollo y sus cadenas</summary>

### NEW-001-en · turno 1 · `informacion_insuficiente`

**Prompt:** Find studies on social isolation among family caregivers.

¿Puedes indicar qué conceptos deben aparecer juntos y cuáles quieres buscar como alternativas?

### NEW-001-pt · turno 1 · `ok`

**Prompt:** Quero pesquisas sobre isolamento social de cuidadores familiares.

- **generica / precisa:** `pesquisas AND "cuidadores familiares" AND "isolamento social" AND quero`

### TURN-01 · turno 1 · `ok`

**Prompt:** Find recent studies of educatinal robotics in rural schools

- **generica / precisa:** `"rural schools" AND "recent studies" AND find AND educatinal AND robotics`
- **doaj / precisa:** `"rural schools" AND "recent studies" AND find AND educatinal AND robotics`

### TURN-02 · turno 1 · `ok`

**Prompt:** Quero artigos sobre acessiblidade digital para idosos em português

- **generica / precisa:** `"quero sobre acessiblidade digital" AND idosos`
- **generica / amplia:** `"quero sobre acessiblidade digital" AND (idosos OR "pessoas idosas")`
- **doaj / precisa:** `"quero sobre acessiblidade digital" AND idosos AND index.language:pt`
- **doaj / amplia:** `"quero sobre acessiblidade digital" AND (idosos OR "pessoas idosas") AND index.language:pt`

### TURN-03 · turno 1 · `ok`

**Prompt:** Busca ("energía solar" OR "energía eólica") AND almacenamiento

- **generica / original:** `("energía solar" OR "energía eólica") AND almacenamiento`
- **doaj / original:** `("energía solar" OR "energía eólica") AND almacenamiento`

### TURN-04 · turno 1 · `ok`

**Prompt:** Busca trabajos sobre sueño y memoria en estudiantes universitarios

- **generica / precisa:** `"trabajos sobre sueño" AND memoria AND "estudiantes universitarios"`

### TURN-04 · turno 2 · `ok`

**Prompt:** Solo publicados en inglés

- **generica / precisa:** `"trabajos sobre sueño" AND memoria AND "estudiantes universitarios"`

### TURN-04 · turno 3 · `fuera_de_tema`

**Prompt:** Ahora sobre biodiversidad marina

La solicitud no corresponde a una búsqueda de literatura académica.

### TURN-05 · turno 1 · `informacion_insuficiente`

**Prompt:** Busca sobre bancos

¿A cuál de estos enfoques se refiere: bancos financieros; bancos de sangre; bancos de datos?

### TURN-05 · turno 2 · `ok`

**Prompt:** Me refiero a bancos de sangre

- **generica / interpretacion:** `"bancos financieros"`
- **generica / interpretacion:** `"bancos de datos"`

</details>

## Prompts y cadenas de la segunda muestra multilingüe en Modal

<details>
<summary>Ver los diez turnos repetidos y sus cadenas</summary>

### NEW-001-en · turno 1 · `ok`

**Prompt:** Find studies on social isolation among family caregivers.

- **generica / precisa:** `"family caregivers" AND "social isolation"`
- **generica / amplia:** `"family caregivers" AND ("social isolation" OR "social alienation")`
- **doaj / precisa:** `"family caregivers" AND "social isolation"`
- **doaj / amplia:** `"family caregivers" AND ("social isolation" OR "social alienation")`

### NEW-001-pt · turno 1 · `ok`

**Prompt:** Quero pesquisas sobre isolamento social de cuidadores familiares.

- **generica / precisa:** `"isolamento social" AND "cuidadores familiares"`

### TURN-01 · turno 1 · `ok`

**Prompt:** Find recent studies of educatinal robotics in rural schools

- **generica / precisa:** `"educational robotics" AND "rural schools"`

### TURN-02 · turno 1 · `ok`

**Prompt:** Quero artigos sobre acessiblidade digital para idosos em português

- **generica / precisa:** `"acessibilidade digital" AND idosos`
- **generica / amplia:** `"acessibilidade digital" AND (idosos OR "pessoas idosas")`
- **doaj / precisa:** `"acessibilidade digital" AND idosos AND index.language:pt`
- **doaj / amplia:** `"acessibilidade digital" AND (idosos OR "pessoas idosas") AND index.language:pt`

### TURN-03 · turno 1 · `ok`

**Prompt:** Busca ("energía solar" OR "energía eólica") AND almacenamiento

- **generica / original:** `("energía solar" OR "energía eólica") AND almacenamiento`
- **doaj / original:** `("energía solar" OR "energía eólica") AND almacenamiento`

### TURN-04 · turno 1 · `ok`

**Prompt:** Busca trabajos sobre sueño y memoria en estudiantes universitarios

- **generica / precisa:** `sueño AND memoria AND "estudiantes universitarios"`
- **generica / ingles:** `sleep AND memory AND ("college students" OR "university students")`
- **generica / bilingue:** `(sueño OR sleep) AND (memoria OR memory) AND ("estudiantes universitarios" OR "college students" OR "university students")`

### TURN-04 · turno 2 · `ok`

**Prompt:** Solo publicados en inglés

- **generica / precisa:** `sueño AND memoria AND "estudiantes universitarios"`
- **generica / ingles:** `sleep AND memory AND ("college students" OR "university students")`
- **generica / bilingue:** `(sueño OR sleep) AND (memoria OR memory) AND ("estudiantes universitarios" OR "college students" OR "university students")`

### TURN-04 · turno 3 · `ok`

**Prompt:** Ahora sobre biodiversidad marina

- **generica / precisa:** `"biodiversidad marina"`
- **generica / ingles:** `"marine biodiversity"`
- **generica / bilingue:** `("biodiversidad marina" OR "marine biodiversity")`
- **doaj / precisa:** `"biodiversidad marina"`
- **doaj / ingles:** `"marine biodiversity"`

### TURN-05 · turno 1 · `informacion_insuficiente`

**Prompt:** Busca sobre bancos

¿A cuál de estos enfoques se refiere: bancos financieros; bancos de sangre; bancos de datos?

### TURN-05 · turno 2 · `ok`

**Prompt:** Me refiero a bancos de sangre

- **generica / precisa:** `"bancos de sangre"`

</details>

## Prompts y cadenas de la regresión de anclas en Modal

<details>
<summary>Ver los 14 casos y sus cadenas</summary>

### CASE-002 · `ok`

**Prompt:** Inteligencia artificial en diagnóstico por imagen de cáncer de mama.

- **generica / precisa:** `"Inteligencia artificial" AND "diagnóstico por imagen" AND "cáncer de mama"`
- **generica / amplia:** `"Inteligencia artificial" AND ("diagnóstico por imagen" OR "diagnóstico por imágenes") AND ("cáncer de mama" OR "neoplasias de la mama")`
- **generica / ingles:** `"artificial intelligence" AND ("image diagnosis" OR "diagnostic imaging") AND ("breast neoplasms" OR "breast cancer")`
- **generica / bilingue:** `("Inteligencia artificial" OR "artificial intelligence") AND ("diagnóstico por imagen" OR "image diagnosis" OR "diagnóstico por imágenes" OR "diagnostic imaging") AND ("cáncer de mama" OR "breast neoplasms" OR "neoplasias de la mama" OR "breast cancer")`

### CASE-003 · `ok`

**Prompt:** Determinantes sociales de la salud mental en adolescentes latinoamericanos.

- **generica / precisa:** `"Determinantes sociales" AND "salud mental" AND adolescentes AND "América Latina"`
- **generica / amplia:** `"Determinantes sociales" AND "salud mental" AND adolescentes AND ("América Latina" OR Latinoamérica)`
- **generica / ingles:** `"social determinants" AND "mental health" AND (teenagers OR adolescents) AND "Latin America"`
- **generica / bilingue:** `("Determinantes sociales" OR "social determinants") AND ("salud mental" OR "mental health") AND (adolescentes OR teenagers OR adolescents) AND ("América Latina" OR "Latin America" OR Latinoamérica)`

### CASE-007 · `ok`

**Prompt:** Eficiencia energética en centros de datos con refrigeración líquida.

- **generica / precisa:** `"Eficiencia energética" AND centros AND datos AND refrigeración AND líquida`
- **generica / ingles:** `"energy efficiency" AND "data centers" AND data AND cooling AND liquid`
- **generica / bilingue:** `("Eficiencia energética" OR "energy efficiency") AND (centros OR "data centers") AND (datos OR data) AND (refrigeración OR cooling) AND (líquida OR liquid)`
- **doaj / precisa:** `"Eficiencia energética" AND centros AND datos AND refrigeración AND líquida`
- **doaj / ingles:** `"energy efficiency" AND "data centers" AND data AND cooling AND liquid`

### CASE-009 · `ok`

**Prompt:** Gemelos digitales en fabricación inteligente e Industria 4.0.

- **generica / precisa:** `"Gemelos digitales" AND "fabricación inteligente" AND "Industria 4.0"`
- **generica / ingles:** `"digital twins" AND "intelligent manufacturing" AND "industry 4.0"`
- **generica / bilingue:** `("Gemelos digitales" OR "digital twins") AND ("fabricación inteligente" OR "intelligent manufacturing") AND ("Industria 4.0" OR "industry 4.0")`
- **doaj / precisa:** `"Gemelos digitales" AND "fabricación inteligente" AND "Industria 4.0"`
- **doaj / ingles:** `"digital twins" AND "intelligent manufacturing" AND "industry 4.0"`

### CASE-015 · `ok`

**Prompt:** Ética de la inteligencia artificial desde la filosofía.

- **generica / precisa:** `Ética AND "inteligencia artificial" AND filosofía`
- **generica / ingles:** `ethics AND "artificial intelligence" AND philosophy`
- **generica / bilingue:** `(Ética OR ethics) AND ("inteligencia artificial" OR "artificial intelligence") AND (filosofía OR philosophy)`

### CASE-017 · `ok`

**Prompt:** Diversidad de género en consejos y rendimiento financiero.

- **generica / precisa:** `"Diversidad de género" AND "consejos de administración" AND "rendimiento financiero"`
- **generica / amplia:** `"Diversidad de género" AND ("consejos de administración" OR "juntas directivas") AND ("rendimiento financiero" OR "desempeño financiero")`
- **generica / ingles:** `"gender diversity" AND ("corporate boards" OR "boards of directors") AND "financial performance"`
- **generica / bilingue:** `("Diversidad de género" OR "gender diversity") AND ("consejos de administración" OR "corporate boards" OR "juntas directivas" OR "boards of directors") AND ("rendimiento financiero" OR "financial performance" OR "desempeño financiero")`
- **doaj / precisa:** `"Diversidad de género" AND "consejos de administración" AND "rendimiento financiero"`
- **doaj / amplia:** `"Diversidad de género" AND ("consejos de administración" OR "juntas directivas") AND ("rendimiento financiero" OR "desempeño financiero")`
- **doaj / ingles:** `"gender diversity" AND ("corporate boards" OR "boards of directors") AND "financial performance"`

### CASE-024 · `ok`

**Prompt:** Microplásticos como vectores de contaminantes en agua dulce.

- **generica / precisa:** `Microplásticos AND "vectores de contaminantes" AND "agua dulce"`
- **generica / ingles:** `microplastics AND "contaminant vectors" AND ("fresh water" OR freshwater)`
- **generica / bilingue:** `(Microplásticos OR microplastics) AND ("vectores de contaminantes" OR "contaminant vectors") AND ("agua dulce" OR "fresh water" OR freshwater)`
- **doaj / precisa:** `Microplásticos AND "vectores de contaminantes" AND "agua dulce"`
- **doaj / ingles:** `microplastics AND "contaminant vectors" AND ("fresh water" OR freshwater)`

### REV-020 · `ok`

**Prompt:** Investiga cuáles son las causas de la deserción universitaria

- **generica / precisa:** `"deserción universitaria"`
- **generica / amplia:** `("deserción universitaria" OR "abandono universitario" OR "abandono de estudios universitarios")`
- **generica / ingles:** `("college dropout" OR "university dropout")`
- **generica / bilingue:** `("deserción universitaria" OR "college dropout" OR "abandono universitario" OR "abandono de estudios universitarios" OR "university dropout")`
- **doaj / precisa:** `"deserción universitaria"`
- **doaj / amplia:** `("deserción universitaria" OR "abandono universitario" OR "abandono de estudios universitarios")`
- **doaj / ingles:** `("college dropout" OR "university dropout")`

### REV-034 · `ok`

**Prompt:** La influencia de la cultura organizacional en la productividad de los empleados

- **generica / precisa:** `"cultura organizacional" AND productividad AND empleados`
- **generica / amplia:** `("cultura organizacional" OR "cultura de la organización") AND productividad AND empleados`
- **generica / ingles:** `"organizational culture" AND productivity AND employees`
- **generica / bilingue:** `("cultura organizacional" OR "organizational culture" OR "cultura de la organización") AND (productividad OR productivity) AND (empleados OR employees)`

### REV-038 · `ok`

**Prompt:** Estudios sobre cáncer de mama en mujeres jóvenes, especialmente en América Latina

- **generica / precisa:** `"cáncer de mama" AND "mujeres jóvenes" AND "América Latina"`
- **generica / amplia:** `("cáncer de mama" OR "neoplasias de la mama") AND "mujeres jóvenes" AND ("América Latina" OR Latinoamérica)`
- **generica / ingles:** `("breast neoplasms" OR "breast cancer") AND "young women" AND "Latin America"`
- **generica / bilingue:** `("cáncer de mama" OR "breast neoplasms" OR "neoplasias de la mama" OR "breast cancer") AND ("mujeres jóvenes" OR "young women") AND ("América Latina" OR "Latin America" OR Latinoamérica)`

### REV-042 · `ok`

**Prompt:** Investigaciones sobre aprendizaje automático aplicado al diagnóstico médico, especialmente en radiología

- **generica / precisa:** `"aprendizaje automático" AND "diagnóstico médico" AND radiología`
- **generica / amplia:** `("aprendizaje automático" OR "aprendizaje de máquina" OR "machine learning") AND "diagnóstico médico" AND radiología`
- **generica / ingles:** `"machine learning" AND "medical diagnosis" AND radiology`
- **generica / bilingue:** `("aprendizaje automático" OR "machine learning" OR "aprendizaje de máquina") AND ("diagnóstico médico" OR "medical diagnosis") AND (radiología OR radiology)`

### REV-048 · `ok`

**Prompt:** Machine learning aplicado a la detección de fraudes financieros

- **generica / precisa:** `"Machine learning" AND detección AND "fraudes financieros"`
- **generica / amplia:** `("Machine learning" OR "aprendizaje automático" OR "aprendizaje de máquina") AND detección AND ("fraudes financieros" OR "fraude financiero")`
- **generica / ingles:** `"machine learning" AND detection AND "financial fraud"`
- **generica / bilingue:** `("Machine learning" OR "aprendizaje automático" OR "aprendizaje de máquina" OR "machine learning") AND (detección OR detection) AND ("fraudes financieros" OR "financial fraud" OR "fraude financiero")`
- **doaj / precisa:** `"Machine learning" AND detección AND "fraudes financieros"`
- **doaj / amplia:** `("Machine learning" OR "aprendizaje automático" OR "aprendizaje de máquina") AND detección AND ("fraudes financieros" OR "fraude financiero")`
- **doaj / ingles:** `"machine learning" AND detection AND "financial fraud"`

### REV-051 · `ok`

**Prompt:** Busca información sobre inteligencia artificial en SciELO, pero que sean investigaciones sobre educación

- **SciELO / precisa:** `"inteligencia artificial" AND educación`
- **SciELO / ingles:** `"artificial intelligence" AND education`
- **generica / precisa:** `"inteligencia artificial" AND educación`
- **generica / ingles:** `"artificial intelligence" AND education`
- **generica / bilingue:** `("inteligencia artificial" OR "artificial intelligence") AND (educación OR education)`

### REV-056 · `ok`

**Prompt:** La relación entre el sueño y la memoria, especialmente en estudiantes universitarios, usando investigaciones de los últimos años

- **generica / precisa:** `sueño AND memoria AND "estudiantes universitarios"`
- **generica / ingles:** `sleep AND memory AND ("college students" OR "university students")`
- **generica / bilingue:** `(sueño OR sleep) AND (memoria OR memory) AND ("estudiantes universitarios" OR "college students" OR "university students")`

</details>

## Prompts y cadenas de la validación histórica con correcciones

<details>
<summary>Ver los 79 casos y sus cadenas</summary>

### CASE-001 · `ok`

**Prompt:** Dieta mediterránea y prevención cardiovascular en adultos mayores.

- **generica / precisa:** `"Dieta mediterránea" AND "prevención cardiovascular" AND "adultos mayores"`
- **generica / amplia:** `"Dieta mediterránea" AND "prevención cardiovascular" AND ("adultos mayores" OR "personas mayores" OR ancianos)`
- **generica / ingles:** `"Mediterranean diet" AND "cardiovascular prevention" AND (elderly OR "older adults")`
- **generica / bilingue:** `("Dieta mediterránea" OR "Mediterranean diet") AND ("prevención cardiovascular" OR "cardiovascular prevention") AND ("adultos mayores" OR elderly OR "personas mayores" OR ancianos OR "older adults")`

### CASE-002 · `ok`

**Prompt:** Inteligencia artificial en diagnóstico por imagen de cáncer de mama.

- **generica / precisa:** `"Inteligencia artificial" AND "diagnóstico por imagen" AND "cáncer de mama"`
- **generica / amplia:** `"Inteligencia artificial" AND ("diagnóstico por imagen" OR "diagnóstico por imágenes") AND ("cáncer de mama" OR "neoplasias de la mama")`
- **generica / ingles:** `"artificial intelligence" AND ("image diagnosis" OR "diagnostic imaging") AND ("breast neoplasms" OR "breast cancer")`
- **generica / bilingue:** `("Inteligencia artificial" OR "artificial intelligence") AND ("diagnóstico por imagen" OR "image diagnosis" OR "diagnóstico por imágenes" OR "diagnostic imaging") AND ("cáncer de mama" OR "breast neoplasms" OR "neoplasias de la mama" OR "breast cancer")`

### CASE-003 · `ok`

**Prompt:** Determinantes sociales de la salud mental en adolescentes latinoamericanos.

- **generica / precisa:** `"Determinantes sociales" AND "salud mental" AND adolescentes AND "América Latina"`
- **generica / amplia:** `"Determinantes sociales" AND "salud mental" AND adolescentes AND ("América Latina" OR Latinoamérica)`
- **generica / ingles:** `"social determinants" AND "mental health" AND (teenagers OR adolescents) AND "Latin America"`
- **generica / bilingue:** `("Determinantes sociales" OR "social determinants") AND ("salud mental" OR "mental health") AND (adolescentes OR teenagers OR adolescents) AND ("América Latina" OR "Latin America" OR Latinoamérica)`

### CASE-004 · `ok`

**Prompt:** COVID-19 y atención primaria en Brasil, en español o portugués.

- **generica / precisa:** `COVID-19 AND "atención primaria" AND Brasil`
- **generica / amplia:** `(COVID-19 OR COVID) AND ("atención primaria" OR "atención primaria de salud") AND Brasil`
- **generica / portugues:** `(COVID OR COVID-19) AND ("atenção básica" OR "atenção primária") AND Brasil`
- **generica / bilingue:** `(COVID-19 OR COVID) AND ("atención primaria" OR "atenção básica" OR "atención primaria de salud" OR "atenção primária") AND Brasil`

### CASE-005 · `ok`

**Prompt:** Resistencia antimicrobiana en infecciones hospitalarias.

- **generica / precisa:** `"Resistencia antimicrobiana" AND "infecciones hospitalarias"`
- **generica / ingles:** `"antimicrobial resistance" AND "hospital-acquired infections"`
- **generica / bilingue:** `("Resistencia antimicrobiana" OR "antimicrobial resistance") AND ("infecciones hospitalarias" OR "hospital-acquired infections")`

### CASE-006 · `ok`

**Prompt:** Control de drones autónomos en entornos urbanos.

- **generica / precisa:** `"Control de drones autónomos" AND "entornos urbanos"`
- **generica / ingles:** `"autonomous drone control" AND "urban environments"`
- **generica / bilingue:** `("Control de drones autónomos" OR "autonomous drone control") AND ("entornos urbanos" OR "urban environments")`
- **doaj / precisa:** `"Control de drones autónomos" AND "entornos urbanos"`
- **doaj / ingles:** `"autonomous drone control" AND "urban environments"`

### CASE-007 · `ok`

**Prompt:** Eficiencia energética en centros de datos con refrigeración líquida.

- **generica / precisa:** `"Eficiencia energética" AND centros AND datos AND refrigeración AND líquida`
- **generica / ingles:** `"energy efficiency" AND "data centers" AND data AND cooling AND liquid`
- **generica / bilingue:** `("Eficiencia energética" OR "energy efficiency") AND (centros OR "data centers") AND (datos OR data) AND (refrigeración OR cooling) AND (líquida OR liquid)`
- **doaj / precisa:** `"Eficiencia energética" AND centros AND datos AND refrigeración AND líquida`
- **doaj / ingles:** `"energy efficiency" AND "data centers" AND data AND cooling AND liquid`

### CASE-008 · `ok`

**Prompt:** Baterías de estado sólido con alta conductividad iónica.

- **generica / precisa:** `Baterías AND estado AND sólido AND alta AND conductividad AND iónica`
- **generica / amplia:** `Baterías AND (estado OR "estado nación" OR "estado soberano") AND sólido AND alta AND conductividad AND iónica`
- **generica / ingles:** `batteries AND state AND solid AND high AND conductivity AND ionic`
- **generica / bilingue:** `(Baterías OR batteries) AND (estado OR state OR "estado nación" OR "estado soberano") AND (sólido OR solid) AND (alta OR high) AND (conductividad OR conductivity) AND (iónica OR ionic)`
- **doaj / precisa:** `Baterías AND estado AND sólido AND alta AND conductividad AND iónica`
- **doaj / amplia:** `Baterías AND (estado OR "estado nación" OR "estado soberano") AND sólido AND alta AND conductividad AND iónica`
- **doaj / ingles:** `batteries AND state AND solid AND high AND conductivity AND ionic`

### CASE-009 · `ok`

**Prompt:** Gemelos digitales en fabricación inteligente e Industria 4.0.

- **generica / precisa:** `"Gemelos digitales" AND "fabricación inteligente" AND "Industria 4.0"`
- **generica / ingles:** `"digital twins" AND "intelligent manufacturing" AND "industry 4.0"`
- **generica / bilingue:** `("Gemelos digitales" OR "digital twins") AND ("fabricación inteligente" OR "intelligent manufacturing") AND ("Industria 4.0" OR "industry 4.0")`
- **doaj / precisa:** `"Gemelos digitales" AND "fabricación inteligente" AND "Industria 4.0"`
- **doaj / ingles:** `"digital twins" AND "intelligent manufacturing" AND "industry 4.0"`

### CASE-010 · `ok`

**Prompt:** Análisis de ciclo de vida de paneles solares fotovoltaicos.

- **generica / precisa:** `Análisis AND "ciclo de vida" AND paneles AND solares AND fotovoltaicos`
- **generica / ingles:** `analysis AND "life cycle" AND panels AND solar AND photovoltaic`
- **generica / bilingue:** `(Análisis OR analysis) AND ("ciclo de vida" OR "life cycle") AND (paneles OR panels) AND (solares OR solar) AND (fotovoltaicos OR photovoltaic)`
- **doaj / precisa:** `Análisis AND "ciclo de vida" AND paneles AND solares AND fotovoltaicos`
- **doaj / ingles:** `analysis AND "life cycle" AND panels AND solar AND photovoltaic`

### CASE-011 · `ok`

**Prompt:** Redes sociales y polarización política en jóvenes.

- **generica / precisa:** `"Redes sociales" AND "polarización política" AND jóvenes`
- **generica / ingles:** `"social media" AND "political polarization" AND youth`
- **generica / bilingue:** `("Redes sociales" OR "social media") AND ("polarización política" OR "political polarization") AND (jóvenes OR youth)`

### CASE-012 · `ok`

**Prompt:** Memoria histórica y posconflicto en Colombia.

- **generica / precisa:** `"Memoria histórica" AND posconflicto AND Colombia`
- **generica / bilingue:** `"Memoria histórica" AND (posconflicto OR post-conflict) AND Colombia`

### CASE-013 · `ok`

**Prompt:** Representación de la mujer en la literatura latinoamericana del siglo XX.

- **generica / precisa:** `"Representación de la mujer" AND "literatura latinoamericana" AND "siglo XX"`
- **generica / amplia:** `"Representación de la mujer" AND ("literatura latinoamericana" OR "literatura hispanoamericana" OR "literatura iberoamericana" OR "literatura sudamericana") AND "siglo XX"`
- **generica / bilingue:** `"Representación de la mujer" AND ("literatura latinoamericana" OR "latin American literature" OR "literatura hispanoamericana" OR "literatura iberoamericana" OR "literatura sudamericana") AND "siglo XX"`

### CASE-014 · `ok`

**Prompt:** Gentrificación y cohesión social en barrios históricos.

- **generica / precisa:** `Gentrificación AND "cohesión social" AND "barrios históricos"`
- **generica / ingles:** `gentrification AND "social cohesion" AND "historic neighborhoods"`
- **generica / bilingue:** `(Gentrificación OR gentrification) AND ("cohesión social" OR "social cohesion") AND ("barrios históricos" OR "historic neighborhoods")`

### CASE-015 · `ok`

**Prompt:** Ética de la inteligencia artificial desde la filosofía.

- **generica / precisa:** `Ética AND "inteligencia artificial" AND filosofía`
- **generica / ingles:** `ethics AND "artificial intelligence" AND philosophy`
- **generica / bilingue:** `(Ética OR ethics) AND ("inteligencia artificial" OR "artificial intelligence") AND (filosofía OR philosophy)`

### CASE-016 · `ok`

**Prompt:** Inversión extranjera directa y emprendimiento local en economías emergentes.

- **generica / precisa:** `"Inversión extranjera directa" AND "emprendimiento local" AND "economías emergentes"`
- **generica / ingles:** `"foreign direct investment" AND "local entrepreneurship" AND "emerging economies"`
- **generica / bilingue:** `("Inversión extranjera directa" OR "foreign direct investment") AND ("emprendimiento local" OR "local entrepreneurship") AND ("economías emergentes" OR "emerging economies")`
- **doaj / precisa:** `"Inversión extranjera directa" AND "emprendimiento local" AND "economías emergentes"`
- **doaj / ingles:** `"foreign direct investment" AND "local entrepreneurship" AND "emerging economies"`

### CASE-017 · `ok`

**Prompt:** Diversidad de género en consejos y rendimiento financiero.

- **generica / precisa:** `"Diversidad de género" AND "consejos de administración" AND "rendimiento financiero"`
- **generica / amplia:** `"Diversidad de género" AND ("consejos de administración" OR "juntas directivas") AND ("rendimiento financiero" OR "desempeño financiero")`
- **generica / ingles:** `"gender diversity" AND ("corporate boards" OR "boards of directors") AND "financial performance"`
- **generica / bilingue:** `("Diversidad de género" OR "gender diversity") AND ("consejos de administración" OR "corporate boards" OR "juntas directivas" OR "boards of directors") AND ("rendimiento financiero" OR "financial performance" OR "desempeño financiero")`
- **doaj / precisa:** `"Diversidad de género" AND "consejos de administración" AND "rendimiento financiero"`
- **doaj / amplia:** `"Diversidad de género" AND ("consejos de administración" OR "juntas directivas") AND ("rendimiento financiero" OR "desempeño financiero")`
- **doaj / ingles:** `"gender diversity" AND ("corporate boards" OR "boards of directors") AND "financial performance"`

### CASE-018 · `ok`

**Prompt:** Comportamiento del consumidor y confianza en el comercio electrónico.

- **generica / precisa:** `"Comportamiento del consumidor" AND confianza AND "comercio electrónico"`
- **generica / amplia:** `"Comportamiento del consumidor" AND confianza AND ("comercio electrónico" OR "comercio en línea")`
- **generica / ingles:** `"consumer behavior" AND trust AND (e-commerce OR "electronic commerce")`
- **generica / bilingue:** `("Comportamiento del consumidor" OR "consumer behavior") AND (confianza OR trust) AND ("comercio electrónico" OR e-commerce OR "comercio en línea" OR "electronic commerce")`
- **doaj / precisa:** `"Comportamiento del consumidor" AND confianza AND "comercio electrónico"`
- **doaj / amplia:** `"Comportamiento del consumidor" AND confianza AND ("comercio electrónico" OR "comercio en línea")`
- **doaj / ingles:** `"consumer behavior" AND trust AND (e-commerce OR "electronic commerce")`

### CASE-019 · `ok`

**Prompt:** Finanzas descentralizadas e inclusión financiera.

- **generica / precisa:** `"Finanzas descentralizadas" AND "inclusión financiera"`
- **generica / ingles:** `"decentralized finance" AND "financial inclusion"`
- **generica / bilingue:** `("Finanzas descentralizadas" OR "decentralized finance") AND ("inclusión financiera" OR "financial inclusion")`
- **doaj / precisa:** `"Finanzas descentralizadas" AND "inclusión financiera"`
- **doaj / ingles:** `"decentralized finance" AND "financial inclusion"`

### CASE-020 · `ok`

**Prompt:** Marketing digital en pymes con estudio de caso.

- **generica / precisa:** `"Marketing digital" AND pymes AND "estudio de caso"`
- **doaj / precisa:** `"Marketing digital" AND pymes AND "estudio de caso"`

### CASE-021 · `ok`

**Prompt:** Cambio climático y biodiversidad en arrecifes de coral.

- **generica / precisa:** `"Cambio climático" AND biodiversidad AND "arrecifes de coral"`
- **generica / ingles:** `"climate change" AND biodiversity AND "coral reefs"`
- **generica / bilingue:** `("Cambio climático" OR "climate change") AND (biodiversidad OR biodiversity) AND ("arrecifes de coral" OR "coral reefs")`
- **doaj / precisa:** `"Cambio climático" AND biodiversidad AND "arrecifes de coral"`
- **doaj / ingles:** `"climate change" AND biodiversity AND "coral reefs"`

### CASE-022 · `ok`

**Prompt:** Remediación de suelos con metales pesados mediante plantas hiperacumuladoras.

- **generica / precisa:** `Remediación AND suelos AND metales AND pesados AND "plantas hiperacumuladoras"`
- **generica / ingles:** `remediation AND soils AND metals AND heavy AND "hyperaccumulating plants"`
- **generica / bilingue:** `(Remediación OR remediation) AND (suelos OR soils) AND (metales OR metals) AND (pesados OR heavy) AND ("plantas hiperacumuladoras" OR "hyperaccumulating plants")`
- **doaj / precisa:** `Remediación AND suelos AND metales AND pesados AND "plantas hiperacumuladoras"`
- **doaj / ingles:** `remediation AND soils AND metals AND heavy AND "hyperaccumulating plants"`

### CASE-023 · `ok`

**Prompt:** Conservación de la Amazonía y servicios ecosistémicos.

- **generica / precisa:** `"Conservación de la Amazonía" AND "servicios ecosistémicos"`
- **generica / ingles:** `"conservation of the Amazon" AND "ecosystem services"`
- **generica / bilingue:** `("Conservación de la Amazonía" OR "conservation of the Amazon") AND ("servicios ecosistémicos" OR "ecosystem services")`
- **doaj / precisa:** `"Conservación de la Amazonía" AND "servicios ecosistémicos"`
- **doaj / ingles:** `"conservation of the Amazon" AND "ecosystem services"`

### CASE-024 · `ok`

**Prompt:** Microplásticos como vectores de contaminantes en agua dulce.

- **generica / precisa:** `Microplásticos AND "vectores de contaminantes" AND "agua dulce"`
- **generica / ingles:** `microplastics AND "contaminant vectors" AND ("fresh water" OR freshwater)`
- **generica / bilingue:** `(Microplásticos OR microplastics) AND ("vectores de contaminantes" OR "contaminant vectors") AND ("agua dulce" OR "fresh water" OR freshwater)`
- **doaj / precisa:** `Microplásticos AND "vectores de contaminantes" AND "agua dulce"`
- **doaj / ingles:** `microplastics AND "contaminant vectors" AND ("fresh water" OR freshwater)`

### CASE-025 · `ok`

**Prompt:** Agricultura regenerativa y salud del suelo.

- **generica / precisa:** `"Agricultura regenerativa" AND "salud del suelo"`
- **generica / ingles:** `"regenerative agriculture" AND "soil health"`
- **generica / bilingue:** `("Agricultura regenerativa" OR "regenerative agriculture") AND ("salud del suelo" OR "soil health")`

### CASE-026 · `ok`

**Prompt:** Superconductores de alta temperatura.

- **generica / precisa:** `"Superconductores de alta temperatura"`
- **generica / ingles:** `"high-temperature superconductors"`
- **generica / bilingue:** `("Superconductores de alta temperatura" OR "high-temperature superconductors")`
- **doaj / precisa:** `"Superconductores de alta temperatura"`
- **doaj / ingles:** `"high-temperature superconductors"`

### CASE-027 · `ok`

**Prompt:** Materia oscura y física de partículas.

- **generica / precisa:** `"Materia oscura" AND "física de partículas"`
- **generica / ingles:** `"dark matter" AND "particle physics"`
- **generica / bilingue:** `("Materia oscura" OR "dark matter") AND ("física de partículas" OR "particle physics")`

### CASE-028 · `ok`

**Prompt:** Plegamiento de proteínas y enfermedades neurodegenerativas.

- **generica / precisa:** `"Plegamiento de proteínas" AND "enfermedades neurodegenerativas"`
- **generica / amplia:** `("Plegamiento de proteínas" OR "plegamiento proteico") AND "enfermedades neurodegenerativas"`
- **generica / ingles:** `"protein folding" AND "neurodegenerative diseases"`
- **generica / bilingue:** `("Plegamiento de proteínas" OR "protein folding" OR "plegamiento proteico") AND ("enfermedades neurodegenerativas" OR "neurodegenerative diseases")`

### CASE-029 · `ok`

**Prompt:** Realidad aumentada en arte interactivo.

- **generica / precisa:** `"Realidad aumentada" AND "arte interactivo"`
- **generica / ingles:** `"augmented reality" AND "interactive art"`
- **generica / bilingue:** `("Realidad aumentada" OR "augmented reality") AND ("arte interactivo" OR "interactive art")`
- **doaj / precisa:** `"Realidad aumentada" AND "arte interactivo"`
- **doaj / ingles:** `"augmented reality" AND "interactive art"`

### CASE-030 · `ok`

**Prompt:** Diseño centrado en el usuario en videojuegos educativos.

- **generica / precisa:** `"videojuegos educativos" AND "Diseño centrado" AND usuario`
- **generica / ingles:** `"educational video games" AND "user-centered design" AND user`
- **generica / bilingue:** `("videojuegos educativos" OR "educational video games") AND ("Diseño centrado" OR "user-centered design") AND (usuario OR user)`

### REV-008 · `informacion_insuficiente`

**Prompt:** Quiero investigar sobre el agua

¿A cuál de estos enfoques se refiere: contaminación del agua; escasez de agua; tratamiento del agua?

### REV-009 · `ok`

**Prompt:** Necesito información sobre la contaminación

- **generica / precisa:** `contaminación`
- **generica / amplia:** `(contaminación OR "contaminación ambiental" OR "contaminación medioambiental")`
- **generica / ingles:** `pollution`
- **generica / bilingue:** `(contaminación OR pollution OR "contaminación ambiental" OR "contaminación medioambiental")`

### REV-010 · `ok`

**Prompt:** Investiga sobre la educación

- **generica / precisa:** `educación`
- **generica / ingles:** `education`
- **generica / bilingue:** `(educación OR education)`

### REV-011 · `ok`

**Prompt:** Quiero saber sobre enfermedades

- **generica / precisa:** `enfermedades`
- **generica / ingles:** `diseases`
- **generica / bilingue:** `(enfermedades OR diseases)`

### REV-012 · `ok`

**Prompt:** El impacto de la tecnología en la sociedad

- **generica / precisa:** `tecnología AND sociedad`
- **generica / ingles:** `technology AND society`
- **generica / bilingue:** `(tecnología OR technology) AND (sociedad OR society)`

### REV-013 · `ok`

**Prompt:** Los efectos del estrés en las personas

- **generica / precisa:** `estrés`
- **generica / amplia:** `(estrés OR "estrés mental")`
- **generica / ingles:** `(stress OR "mental stress")`
- **generica / bilingue:** `(estrés OR stress OR "estrés mental" OR "mental stress")`

### REV-014 · `ok`

**Prompt:** Recomiéndame artículos científicos sobre el cambio climático

- **generica / precisa:** `"cambio climático"`
- **generica / ingles:** `"climate change"`
- **generica / bilingue:** `("cambio climático" OR "climate change")`

### REV-015 · `ok`

**Prompt:** ¿Qué bases de datos tienen información sobre energías renovables?

- **generica / precisa:** `"energías renovables"`
- **generica / ingles:** `"renewable energy"`
- **generica / bilingue:** `("energías renovables" OR "renewable energy")`

### REV-016 · `ok`

**Prompt:** Busco revistas académicas que hablen sobre enfermedades cardiovasculares

- **generica / precisa:** `"enfermedades cardiovasculares"`
- **generica / ingles:** `"cardiovascular diseases"`
- **generica / bilingue:** `("enfermedades cardiovasculares" OR "cardiovascular diseases")`

### REV-017 · `ok`

**Prompt:** Necesito encontrar documentos científicos sobre el uso de la inteligencia artificial en medicina

- **generica / precisa:** `"inteligencia artificial" AND medicina`
- **generica / ingles:** `"artificial intelligence" AND medicine`
- **generica / bilingue:** `("inteligencia artificial" OR "artificial intelligence") AND (medicina OR medicine)`

### REV-018 · `ok`

**Prompt:** ¿En qué repositorios puedo consultar investigaciones sobre seguridad informática?

- **generica / precisa:** `"seguridad informática"`
- **generica / amplia:** `("seguridad informática" OR ciberseguridad)`
- **generica / ingles:** `"information security"`
- **generica / bilingue:** `("seguridad informática" OR "information security" OR ciberseguridad)`

### REV-019 · `ok`

**Prompt:** Quiero artículos indexados en Scopus y Web of Science sobre robótica educativa

- **Scopus / precisa:** `TITLE-ABS-KEY("robótica educativa")`
- **Scopus / ingles:** `TITLE-ABS-KEY("educational robotics")`
- **Web of Science / precisa:** `TS=("robótica educativa")`
- **Web of Science / ingles:** `TS=("educational robotics")`
- **generica / precisa:** `"robótica educativa"`
- **generica / ingles:** `"educational robotics"`
- **generica / bilingue:** `("robótica educativa" OR "educational robotics")`

### REV-020 · `ok`

**Prompt:** Investiga cuáles son las causas de la deserción universitaria

- **generica / precisa:** `"deserción universitaria"`
- **generica / amplia:** `("deserción universitaria" OR "abandono universitario" OR "abandono de estudios universitarios")`
- **generica / ingles:** `("college dropout" OR "university dropout")`
- **generica / bilingue:** `("deserción universitaria" OR "college dropout" OR "abandono universitario" OR "abandono de estudios universitarios" OR "university dropout")`
- **doaj / precisa:** `"deserción universitaria"`
- **doaj / amplia:** `("deserción universitaria" OR "abandono universitario" OR "abandono de estudios universitarios")`
- **doaj / ingles:** `("college dropout" OR "university dropout")`

### REV-021 · `ok`

**Prompt:** Explícame qué relación existe entre la alimentación y la salud mental

- **generica / precisa:** `alimentación AND "salud mental"`
- **generica / ingles:** `nutrition AND "mental health"`
- **generica / bilingue:** `(alimentación OR nutrition) AND ("salud mental" OR "mental health")`

### REV-022 · `ok`

**Prompt:** Quisiera conocer más acerca de los conflictos sociales

- **generica / precisa:** `"conflictos sociales"`

### REV-023 · `ok`

**Prompt:** Ayúdame a encontrar información sobre la evolución del aprendizaje automático

- **generica / precisa:** `"evolución del aprendizaje automático"`
- **generica / amplia:** `("evolución del aprendizaje automático" OR "evolución del machine learning")`
- **generica / ingles:** `"evolution of machine learning"`
- **generica / bilingue:** `("evolución del aprendizaje automático" OR "evolution of machine learning" OR "evolución del machine learning")`
- **doaj / precisa:** `"evolución del aprendizaje automático"`
- **doaj / amplia:** `("evolución del aprendizaje automático" OR "evolución del machine learning")`
- **doaj / ingles:** `"evolution of machine learning"`

### REV-024 · `ok`

**Prompt:** Dame fuentes confiables para estudiar la biodiversidad marina

- **generica / precisa:** `"biodiversidad marina"`
- **generica / ingles:** `"marine biodiversity"`
- **generica / bilingue:** `("biodiversidad marina" OR "marine biodiversity")`

### REV-025 · `ok`

**Prompt:** Necesito una buena búsqueda académica para encontrar información sobre la ansiedad en adolescentes

- **generica / precisa:** `ansiedad AND adolescentes`
- **generica / ingles:** `anxiety AND (teenagers OR adolescents)`
- **generica / bilingue:** `(ansiedad OR anxiety) AND (adolescentes OR teenagers OR adolescents)`

### REV-026 · `ok`

**Prompt:** Quiero investigar el tema de los videojuegos, preferiblemente en artículos de acceso abierto

- **generica / precisa:** `videojuegos`
- **doaj / precisa:** `videojuegos`

### REV-027 · `ok`

**Prompt:** Estoy haciendo una tesis y necesito investigar los efectos de la migración en la economía

- **generica / precisa:** `migración AND economía`
- **generica / amplia:** `(migración OR "migración internacional") AND economía`
- **generica / ingles:** `migration AND economy`
- **generica / bilingue:** `(migración OR migration OR "migración internacional") AND (economía OR economy)`
- **doaj / precisa:** `migración AND economía`
- **doaj / amplia:** `(migración OR "migración internacional") AND economía`
- **doaj / ingles:** `migration AND economy`

### REV-028 · `ok`

**Prompt:** Necesito papers relacionados con el impacto de las redes sociales en la autoestima

- **generica / precisa:** `"redes sociales" AND autoestima`
- **generica / ingles:** `"social media" AND self-esteem`
- **generica / bilingue:** `("redes sociales" OR "social media") AND (autoestima OR self-esteem)`

### REV-029 · `ok`

**Prompt:** Para un trabajo universitario, quiero conocer los avances en nanotecnología

- **generica / precisa:** `nanotecnología`
- **generica / ingles:** `nanotechnology`
- **generica / bilingue:** `(nanotecnología OR nanotechnology)`
- **doaj / precisa:** `nanotecnología`
- **doaj / ingles:** `nanotechnology`

### REV-030 · `ok`

**Prompt:** Quiero buscar información científica y actualizada sobre la resistencia bacteriana

- **generica / precisa:** `"resistencia bacteriana"`
- **generica / amplia:** `("resistencia bacteriana" OR "resistencia microbiana")`
- **generica / ingles:** `"bacterial resistance"`
- **generica / bilingue:** `("resistencia bacteriana" OR "bacterial resistance" OR "resistencia microbiana")`

### REV-031 · `ok`

**Prompt:** La relación entre la inteligencia artificial, la educación y el rendimiento académico

- **generica / precisa:** `"inteligencia artificial" AND educación AND "rendimiento académico"`
- **generica / amplia:** `"inteligencia artificial" AND educación AND ("rendimiento académico" OR "rendimiento escolar" OR "rendimiento del estudiante" OR "rendimiento estudiantil")`
- **generica / ingles:** `"artificial intelligence" AND education AND ("academic performance" OR "academic achievement")`
- **generica / bilingue:** `("inteligencia artificial" OR "artificial intelligence") AND (educación OR education) AND ("rendimiento académico" OR "academic performance" OR "rendimiento escolar" OR "rendimiento del estudiante" OR "rendimiento estudiantil" OR "academic achievement")`

### REV-032 · `ok`

**Prompt:** Cómo afecta la deforestación a la biodiversidad y al cambio climático

- **generica / precisa:** `deforestación AND biodiversidad AND "cambio climático"`
- **generica / ingles:** `deforestation AND biodiversity AND "climate change"`
- **generica / bilingue:** `(deforestación OR deforestation) AND (biodiversidad OR biodiversity) AND ("cambio climático" OR "climate change")`
- **doaj / precisa:** `deforestación AND biodiversidad AND "cambio climático"`
- **doaj / ingles:** `deforestation AND biodiversity AND "climate change"`

### REV-033 · `ok`

**Prompt:** El uso de microorganismos para tratar aguas residuales industriales

- **generica / precisa:** `microorganismos AND "tratamiento de aguas residuales" AND industriales`
- **generica / amplia:** `microorganismos AND ("tratamiento de aguas residuales" OR "tratamiento de agua residual") AND industriales`
- **generica / ingles:** `microorganisms AND "wastewater treatment" AND industrial`
- **generica / bilingue:** `(microorganismos OR microorganisms) AND ("tratamiento de aguas residuales" OR "wastewater treatment" OR "tratamiento de agua residual") AND (industriales OR industrial)`
- **doaj / precisa:** `microorganismos AND "tratamiento de aguas residuales" AND industriales`
- **doaj / amplia:** `microorganismos AND ("tratamiento de aguas residuales" OR "tratamiento de agua residual") AND industriales`
- **doaj / ingles:** `microorganisms AND "wastewater treatment" AND industrial`

### REV-034 · `ok`

**Prompt:** La influencia de la cultura organizacional en la productividad de los empleados

- **generica / precisa:** `"cultura organizacional" AND productividad AND empleados`
- **generica / amplia:** `("cultura organizacional" OR "cultura de la organización") AND productividad AND empleados`
- **generica / ingles:** `"organizational culture" AND productivity AND employees`
- **generica / bilingue:** `("cultura organizacional" OR "organizational culture" OR "cultura de la organización") AND (productividad OR productivity) AND (empleados OR employees)`

### REV-035 · `ok`

**Prompt:** Ciberseguridad, protección de datos y privacidad en aplicaciones móviles

- **generica / precisa:** `Ciberseguridad AND "protección de datos" AND privacidad AND "aplicaciones móviles"`
- **generica / ingles:** `cybersecurity AND "data protection" AND privacy AND "mobile applications"`
- **generica / bilingue:** `(Ciberseguridad OR cybersecurity) AND ("protección de datos" OR "data protection") AND (privacidad OR privacy) AND ("aplicaciones móviles" OR "mobile applications")`

### REV-036 · `ok`

**Prompt:** Los efectos psicológicos, sociales y económicos del desempleo juvenil

- **generica / precisa:** `"desempleo juvenil"`
- **generica / ingles:** `"youth unemployment"`
- **generica / bilingue:** `("desempleo juvenil" OR "youth unemployment")`

### REV-037 · `ok`

**Prompt:** Quiero investigar sobre inteligencia artificial en educación, pero no sobre programación

- **generica / precisa:** `"inteligencia artificial" AND educación AND NOT programación`

### REV-038 · `ok`

**Prompt:** Estudios sobre cáncer de mama en mujeres jóvenes, especialmente en América Latina

- **generica / precisa:** `"cáncer de mama" AND "mujeres jóvenes" AND "América Latina"`
- **generica / amplia:** `("cáncer de mama" OR "neoplasias de la mama") AND "mujeres jóvenes" AND ("América Latina" OR Latinoamérica)`
- **generica / ingles:** `("breast neoplasms" OR "breast cancer") AND "young women" AND "Latin America"`
- **generica / bilingue:** `("cáncer de mama" OR "breast neoplasms" OR "neoplasias de la mama" OR "breast cancer") AND ("mujeres jóvenes" OR "young women") AND ("América Latina" OR "Latin America" OR Latinoamérica)`

### REV-039 · `ok`

**Prompt:** Investigar sobre energías renovables desde una perspectiva económica y no ambiental

- **generica / precisa:** `"energías renovables" AND economía`
- **generica / ingles:** `"renewable energies" AND economy`
- **generica / bilingue:** `("energías renovables" OR "renewable energies") AND (economía OR economy)`
- **doaj / precisa:** `"energías renovables" AND economía`
- **doaj / ingles:** `"renewable energies" AND economy`

### REV-040 · `ok`

**Prompt:** El impacto de las redes sociales en la salud mental de adolescentes entre 13 y 18 años

- **generica / precisa:** `"redes sociales" AND "salud mental" AND adolescentes`
- **generica / ingles:** `"social media" AND "mental health" AND (teenagers OR adolescents)`
- **generica / bilingue:** `("redes sociales" OR "social media") AND ("salud mental" OR "mental health") AND (adolescentes OR teenagers OR adolescents)`

### REV-041 · `ok`

**Prompt:** Quiero estudiar los efectos de la contaminación del aire en niños, excluyendo los efectos en adultos

- **generica / precisa:** `"contaminación del aire" AND niños`
- **generica / ingles:** `"air pollution" AND (child OR children)`
- **generica / bilingue:** `("contaminación del aire" OR "air pollution") AND (niños OR child OR children)`

### REV-042 · `ok`

**Prompt:** Investigaciones sobre aprendizaje automático aplicado al diagnóstico médico, especialmente en radiología

- **generica / precisa:** `"aprendizaje automático" AND "diagnóstico médico" AND radiología`
- **generica / amplia:** `("aprendizaje automático" OR "aprendizaje de máquina" OR "machine learning") AND "diagnóstico médico" AND radiología`
- **generica / ingles:** `"machine learning" AND "medical diagnosis" AND radiology`
- **generica / bilingue:** `("aprendizaje automático" OR "machine learning" OR "aprendizaje de máquina") AND ("diagnóstico médico" OR "medical diagnosis") AND (radiología OR radiology)`

### REV-043 · `informacion_insuficiente`

**Prompt:** Quiero investigar sobre bancos

¿A cuál de estos enfoques se refiere: bancos financieros; bancos de sangre; bancos de datos?

### REV-044 · `informacion_insuficiente`

**Prompt:** Estudios sobre jaguares

¿A cuál de estos enfoques se refiere: jaguares animales; vehículos Jaguar; equipos deportivos Jaguares?

### REV-045 · `ok`

**Prompt:** La IA y sus efectos en los niños

- **generica / precisa:** `"IA los niños"`

### REV-046 · `ok`

**Prompt:** Investigaciones sobre el calentamiento global y sus concecuencias

- **generica / precisa:** `"calentamiento global"`
- **generica / amplia:** `("calentamiento global" OR "calentamiento de la tierra")`
- **generica / ingles:** `"global warming"`
- **generica / bilingue:** `("calentamiento global" OR "global warming" OR "calentamiento de la tierra")`
- **doaj / precisa:** `"calentamiento global"`
- **doaj / amplia:** `("calentamiento global" OR "calentamiento de la tierra")`
- **doaj / ingles:** `"global warming"`

### REV-047 · `ok`

**Prompt:** Como afecta el uso del celu a los estudiantes

- **generica / precisa:** `"celu a los estudiantes"`

### REV-048 · `ok`

**Prompt:** Machine learning aplicado a la detección de fraudes financieros

- **generica / precisa:** `"Machine learning" AND detección AND "fraudes financieros"`
- **generica / amplia:** `("Machine learning" OR "aprendizaje automático" OR "aprendizaje de máquina") AND detección AND ("fraudes financieros" OR "fraude financiero")`
- **generica / ingles:** `"machine learning" AND detection AND "financial fraud"`
- **generica / bilingue:** `("Machine learning" OR "aprendizaje automático" OR "aprendizaje de máquina" OR "machine learning") AND (detección OR detection) AND ("fraudes financieros" OR "financial fraud" OR "fraude financiero")`
- **doaj / precisa:** `"Machine learning" AND detección AND "fraudes financieros"`
- **doaj / amplia:** `("Machine learning" OR "aprendizaje automático" OR "aprendizaje de máquina") AND detección AND ("fraudes financieros" OR "fraude financiero")`
- **doaj / ingles:** `"machine learning" AND detection AND "financial fraud"`

### REV-049 · `ok`

**Prompt:** El impacto de las fake news en la opinión pública

- **generica / precisa:** `"fake news" AND "opinión pública"`
- **doaj / precisa:** `"fake news" AND "opinión pública"`

### REV-050 · `informacion_insuficiente`

**Prompt:** Necesito revistas científicas sobre algo relacionado con la ingeniería, todavía no tengo claro qué

¿Qué aspecto específico de la ingeniería te interesa investigar?

### REV-051 · `ok`

**Prompt:** Busca información sobre inteligencia artificial en SciELO, pero que sean investigaciones sobre educación

- **SciELO / precisa:** `"inteligencia artificial" AND educación`
- **SciELO / ingles:** `"artificial intelligence" AND education`
- **generica / precisa:** `"inteligencia artificial" AND educación`
- **generica / ingles:** `"artificial intelligence" AND education`
- **generica / bilingue:** `("inteligencia artificial" OR "artificial intelligence") AND (educación OR education)`

### REV-052 · `informacion_insuficiente`

**Prompt:** Quiero investigar los efectos de la música. No sé si desde la psicología o la medicina

¿Desde qué disciplina desea investigar los efectos de la música: psicología o medicina?

### REV-053 · `informacion_insuficiente`

**Prompt:** Necesito investigaciones sobre la inteligencia artificial, el machine learning y las redes neuronales, pero no sé si son lo mismo

¿Qué significa exactamente que no sepas si son lo mismo? ¿Estás buscando investigaciones sobre cada uno por separado o sobre su relación entre sí?

### REV-054 · `ok`

**Prompt:** Quiero una búsqueda sobre los efectos negativos y positivos de la energía nuclear

- **generica / precisa:** `"energía nuclear"`
- **generica / amplia:** `("energía nuclear" OR "energía atómica")`
- **generica / ingles:** `"nuclear energy"`
- **generica / bilingue:** `("energía nuclear" OR "nuclear energy" OR "energía atómica")`

### REV-055 · `ok`

**Prompt:** Estudios sobre inteligencia artificial en la educación. Que no sean sobre ChatGPT

- **generica / precisa:** `"inteligencia artificial" AND educación AND NOT ChatGPT`
- **doaj / precisa:** `"inteligencia artificial" AND educación AND NOT (bibjson.title:ChatGPT OR abstract:ChatGPT)`

### REV-056 · `ok`

**Prompt:** La relación entre el sueño y la memoria, especialmente en estudiantes universitarios, usando investigaciones de los últimos años

- **generica / precisa:** `sueño AND memoria AND "estudiantes universitarios"`
- **generica / ingles:** `sleep AND memory AND ("college students" OR "university students")`
- **generica / bilingue:** `(sueño OR sleep) AND (memoria OR memory) AND ("estudiantes universitarios" OR "college students" OR "university students")`

</details>

## Prompts y cadenas de la comprobación de vocabulario

El prompt de `TURN-02` conserva la errata original «acessiblidade»; el agente la corrigió a «acessibilidade» y mantuvo el filtro de portugués.

<details>
<summary>Ver los tres casos y sus cadenas exactas</summary>

### NEW-001-en · `ok`

**Prompt:** Find studies on social isolation among family caregivers.

- **generica / precisa:** `"social isolation" AND "family caregivers"`
- **doaj / precisa:** `"social isolation" AND "family caregivers"`

### NEW-001-pt · `ok`

**Prompt:** Quero pesquisas sobre isolamento social de cuidadores familiares.

- **generica / precisa:** `"isolamento social" AND "cuidadores familiares"`
- **generica / ingles:** `"social isolation" AND "family caregivers"`
- **generica / bilingue:** `("isolamento social" OR "social isolation") AND ("cuidadores familiares" OR "family caregivers")`

### TURN-02 · `ok`

**Prompt:** Quero artigos sobre acessiblidade digital para idosos em português

- **generica / precisa:** `idosos AND "acessibilidade digital"`
- **generica / amplia:** `(idosos OR "pessoas idosas") AND "acessibilidade digital"`
- **doaj / precisa:** `idosos AND "acessibilidade digital" AND index.language:pt`
- **doaj / amplia:** `(idosos OR "pessoas idosas") AND "acessibilidade digital" AND index.language:pt`

</details>
