# Análisis de resultados del mapa de conceptos y siguientes cambios

Basado en `comparacion.md`, `prompts-y-cadenas.md` (79 casos, 264 cadenas) y `flujo-actual-del-agente_1.md`.
No he visto el código ni `concept_map.md`; las causas que propongo se infieren de la documentación y de las salidas, y conviene confirmarlas con trazas.

---

## 1. Resumen ejecutivo

**El cambio funcionó en lo estructural y se nota.** Las cadenas pasaron de ser casi frases del prompt unidas con `AND` a cadenas con frases entre comillas (524/524 en las generales), grupos `OR` (110 cadenas frente a 7), variantes por intención y versión bilingüe. Se resolvieron los fallos más visibles de la línea base: conectores filtrados (`AND y sus efectos`), siglas sin expandir (`IA`), typos propagados (`concecuencias`), jerga (`celu` → `"teléfono móvil"`), polisemia (REV-008/009/043/044 ahora piden aclaración) y el estado `informacion_insuficiente` por falta de cobertura (23 → 7). Las justificaciones pasaron de ~357 a ~76 caracteres.

**Pero aparecieron problemas nuevos, y el más importante no es de recuperación sino de semántica.** La lectura manual de las 264 cadenas muestra cinco familias de fallo que los números agregados no detectan:

1. **Regresiones por fallback:** tres casos (REV-038, 042, 048) devuelven *toda la consulta como una sola frase entre comillas*. Eso garantiza cero resultados.
2. **Sinónimos que no lo son:** el modelo mete hiperónimos, términos relacionados y errores de sentido dentro de los `OR` (`consejos` = «asesoramiento financiero» en vez de *consejos de administración*; `IA` como sinónimo de «Ética de la inteligencia artificial»; `agua potable` por `agua dulce`; `reformas urbanas` por `gentrificación`).
3. **Granularidad aún gruesa:** frases largas entrecomilladas como un solo concepto (`"adolescentes latinoamericanos"`, `"confianza en el comercio electrónico"`, `"Control de drones autónomos"`) que casi nadie escribe así.
4. **Traducción parcial:** muchas cadenas bilingües traducen un grupo y dejan los demás en español (`(IA OR "Artificial intelligence") AND medicina`), y los 525 términos rechazados de 819 (64 %) sugieren que el filtro es demasiado agresivo o está mal calibrado.
5. **Las cadenas de plataforma (DOAJ) están rotas por diseño:** 0 de 71 llevan comillas ni paréntesis, y las variantes «bilingües» mezclan idiomas en una misma cadena (`autonomous drones AND entornos urbanos`).

**Conclusión:** la siguiente ronda no debería añadir más generación, sino **controlar la calidad de lo que ya se genera**: arreglar los fallbacks, endurecer la revisión semántica, afinar la granularidad, corregir las cadenas de plataforma y medir pertinencia, no solo conteo de resultados.

---

## 2. Cómo leer los números (con cuidado)

| Métrica | Línea base | Mapa | Lectura |
| --- | --- | --- | --- |
| Estados `informacion_insuficiente` | 23 | 7 | Mejora real; 4 de los casos que ya no tienen cadena son aclaraciones deseadas. |
| Cadenas con comillas | 0 | 175 (524/524 frases en generales) | Mejora real. |
| Cadenas con `OR` | 7 | 110 | Mejora real. |
| Cadenas con resultados cero | 42/119 (35 %) | 76/264 (29 %) | Mejora **modesta**; ver por variante. |
| Casos con ≥1 resultado | 52 | 61 | **Sesgado:** se pasó de 1.6 a 3.7 cadenas por caso; con más intentos, más probabilidad de acertar con alguno. |
| Propuestas rechazadas | — | 525/819 (64 %) | Demasiado alto; no sabemos por qué (falta desglose). |
| Términos medios por grupo | — | 2.57 | Por debajo del objetivo (≥3) que fijamos. |
| Grupos con inglés | — | 110/150 (73 %) | 40 grupos sin traducción; en cadenas con 2-3 grupos, la mayoría tiene alguno sin traducir. |

### 2.1 Resultados por variante (el dato más útil)

| Variante | Cero resultados | % cero | Mediana de resultados |
| --- | ---: | ---: | ---: |
| precisa | 37/96 | 38.5 % | 3 |
| amplia | 16/65 | 24.6 % | 17 |
| bilingüe | 22/85 | 25.9 % | 37 |
| inglés | 1/18 | **5.6 %** | **139.5** |

Tres consecuencias:

- **La variante `precisa` es la que más falla y es la que el usuario ve primero.** Un 38.5 % de ceros y una mediana de 3 resultados indican que está demasiado restringida (frases largas, términos no sinónimos de uso real).
- **La variante en inglés es la más productiva con diferencia.** DOAJ (y la mayoría de índices) está dominado por contenido en inglés. Para temas técnicos, el inglés debería ser ciudadano de primera clase, no un extra.
- **DOAJ no es un juez neutral.** «Cero resultados en DOAJ» mezcla calidad de la cadena con cobertura de DOAJ (solo revistas de acceso abierto). Hace falta un segundo motor (ver §7).

### 2.2 Lo que parece regresión y no lo es

De los 7 casos que «dejaron de recuperar», cuatro son aclaraciones intencionales (REV-008, 009, 043, 044). **Las tres regresiones reales son REV-038, REV-048 y REV-056** (ver H1 y H2).

---

## 3. Hallazgos nuevos

### H1. El fallback literal produce frases enteras entre comillas

| Caso | Cadena actual |
| --- | --- |
| REV-038 | `"cáncer de mama en mujeres jóvenes especialmente en América Latina"` |
| REV-042 | `"aprendizaje automático aplicado al diagnóstico médico especialmente en radiología"` |
| REV-048 | `"Machine learning aplicado a la detección de fraudes financieros"` |

Es el comportamiento documentado en 12.2: si la propuesta del modelo no cubre el tema, «conserva el texto original pertinente». Al combinarlo con la regla de comillas para frases, el resultado es el peor posible. Estos tres casos son prompts con construcciones del tipo *«X aplicado a Y»*, *«especialmente en…»*, que parecen disparar el fallo del mapa. Además, solo hay una cadena (sin variantes) y sin `OR`.

**Falta saber:** con qué frecuencia cae el mapa en el fallback, y por qué (JSON inválido, truncado, validación de cobertura, descarte de grupos redundantes). Esto debe quedar registrado.

### H2. Andamiaje retórico que vuelve a colarse en el texto

| Caso | Cadena | Problema |
| --- | --- | --- |
| REV-056 | `"especialmente en estudiantes universitarios" AND sueño AND memoria` | «especialmente en» dentro de la frase |
| CASE-015 | `"Ética de la inteligencia artificial" AND "desde la filosofía"` | «desde la» dentro de la frase |
| REV-020 | `causas AND "deserción universitaria"` | «causas» como operando obligatorio, sin variantes `amplia` ni `bilingüe` |
| REV-034 | `... AND influencia AND empleados AND productividad` | «influencia» como operando obligatorio (en `amplia`, un grupo `AND` obligatorio) |
| REV-013 | `estrés AND personas` | «personas» no aporta nada |
| REV-012 | `tecnología AND sociedad` | Demasiado genérico; no se pide aclaración |
| REV-054 | `("efectos negativos" OR "efectos positivos")` | Frases con baja frecuencia real; mejor `riesgos`, `beneficios`, `impacto` |

Las palabras de relación (*efectos, influencia, causas, impacto*) deberían ser **grupos opcionales** o desaparecer. Hoy convive la política nueva con la antigua.

### H3. Los `OR` contienen términos que no son equivalentes

El segundo paso de revisión existe, pero deja pasar errores claros. Clasificados por tipo:

| Tipo de error | Ejemplos |
| --- | --- |
| **Error de sentido (polisemia)** | CASE-017: `consejos OR "asesoramiento financiero" OR "recomendaciones financieras"`. En «diversidad de género en consejos» *consejos* son *consejos de administración / juntas directivas* (*boards of directors*). |
| **Término no equivalente (relacionado)** | CASE-011: `"plataformas digitales"` por *redes sociales*, `"divergencia ideológica"` por *polarización política*. CASE-014: `"reformas urbanas"` por *gentrificación*. CASE-024: `"agua potable"` por *agua dulce*. CASE-012: `"memoria colectiva"` por *memoria histórica*. REV-034: `"estructura organizacional"` por *cultura organizacional*. REV-010: `aprendizaje`, `formación` por *educación*. |
| **Hiperónimo (más amplio)** | CASE-023: `"conservación de ecosistemas tropicales"`, `"protección de bosques tropicales"` por *conservación de la Amazonía*. |
| **Sigla ambigua o de 2 letras** | `MP` (CASE-024), `AR` (CASE-029), `IA` (CASE-015, REV-045, REV-051). Generan ruido (en portugués, *ia* es una palabra común; `AR` es Argentina/ar/…). |
| **Sinónimo mal asignado a una frase compleja** | CASE-015: `("Ética de la inteligencia artificial" OR IA)`. `IA` no es sinónimo de *ética de la IA*; abre la búsqueda a toda la IA. |
| **Términos inexistentes o híbridos** | REV-022: `"conflitos sociales"` (mezcla español/portugués). REV-034: `"Culture of work"`. REV-032: `"perdida de bosques"` (sin tilde) y `desbosque`. |
| **Traducción faltante evidente** | CASE-014 (*gentrification*), CASE-009 (*smart manufacturing*), CASE-001 (*older adults*), REV-017 (*medicine*). |

Aquí hay una limitación de fondo: el 4B sigue produciendo estos errores aunque haya una segunda llamada de revisión. Hace falta una revisión más estructurada, no solo «¿es equivalente?» (ver P2).

### H4. Granularidad: conceptos entrecomillados demasiado largos

Distribución de frases entrecomilladas en las cadenas generales (524 en total):

| Palabras | Frases |
| ---: | ---: |
| 2 | 363 |
| 3 | 96 |
| 4 | 46 |
| 5 o más | 19 |

Las 65 frases de ≥4 palabras (12 %) son sospechosas: `"confianza en el comercio electrónico"`, `"Control de drones autónomos"`, `"Análisis de ciclo de vida"`, `"enfermedades degenerativas del sistema nervioso"`. Las poblaciones compuestas son aún peores:

- **CASE-003** (`"adolescentes latinoamericanos" AND "Determinantes sociales" AND "salud mental"`): **0 resultados en las dos cadenas.** Debió ser `adolescentes` AND (`"América Latina"` OR `"Latin America"`) AND `"determinantes sociales"` AND `"salud mental"`.
- **CASE-001**: solo 1 resultado como máximo, porque `"adultos mayores"` quedó sin equivalentes (`"personas mayores"`, `ancianos`, `"older adults"`, `elderly`).

Regla práctica: **separar la cabeza nominal de sus modificadores** (población + región, objeto + contexto, método + objeto) y entrecomillar solo frases de hasta 3-4 palabras que existan como término.

### H5. Traducción parcial y rechazo masivo

- 40 de 150 grupos (27 %) no tienen término en inglés, y en las cadenas bilingües esto produce mezclas del tipo `(IA OR "Artificial intelligence") AND medicina`, `marina AND (biodiversidad OR Biodiversity)`, `(tecnología OR Technology) AND sociedad`.
- 525 de 819 propuestas (64 %) fueron rechazadas, pero no tenemos el desglose por motivo (E5, revisión por LLM, duplicado, idioma) ni por tipo de término (sinónimo, traducción, sigla).
- **Posible causa técnica:** la documentación de la familia E5 indica que la similitud coseno de sus embeddings se concentra en un rango alto (típicamente 0.7–1.0), incluso para textos poco relacionados. Un umbral único de 0.80 puede ser a la vez laxo (admite relacionados) y arbitrario (rechaza traducciones correctas). Verifica además que se use el prefijo `query:` en ambos lados. Es una hipótesis: hay que medirla con un conjunto de pares etiquetados.
- Los términos en inglés llegan con **mayúsculas inconsistentes** (`Climate change`, `Mental health`, `Nanotechnology`, `Academic achievement`), residuo de vocabularios controlados. No afecta a la búsqueda, pero resta calidad.

### H6. Las cadenas de plataforma (DOAJ) no están bien construidas

Datos: 71 cadenas DOAJ, 27 de 79 casos, **ninguna con comillas ni paréntesis**.

- Se repartieron los grupos `OR` en cadenas separadas sin paréntesis, pero también se **mezclan idiomas** dentro de una misma cadena: `autonomous drones AND entornos urbanos` (CASE-006), `energy efficiency AND centros de datos AND refrigeración líquida` (CASE-007), `Climate change AND biodiversidad AND arrecifes de coral` (CASE-021). Eso solo recupera documentos con metadatos bilingües. Los «variantes bilingües» de DOAJ no son variantes bilingües reales.
- Sin comillas, `Baterías de estado sólido AND alta conductividad iónica` se evalúa como palabras sueltas, no como frase.
- **Evidencia a favor de que DOAJ sí admite comillas y paréntesis:** las 188 cadenas generales (con ambos) se ejecutaron en DOAJ con respuesta válida y varias devolvieron cientos de resultados. Sugiere que el catálogo declara una sintaxis más pobre que la real (a verificar con una prueba controlada; ver P1.3).
- Consecuencia para la evaluación: los 76 ceros de DOAJ incluyen cadenas generales (bien formadas) y cadenas de plataforma (mal formadas). Hoy no podemos separar el efecto.
- Además, CASE-006 tiene 6 cadenas (3 generales + 3 DOAJ). En 19 casos hay 6 cadenas. Es demasiado para el usuario.

### H7. Exclusiones (`NOT`) con comportamiento incoherente con lo documentado

El flujo dice que una negación que forma parte del objeto de estudio no se convierte en exclusión. Sin embargo:

| Caso | Cadena | Problema |
| --- | --- | --- |
| REV-039 | `"energías renovables" AND economía AND NOT ambiental` | «no ambiental» expresa enfoque, no exclusión. `NOT ambiental` elimina la mayoría de estudios económicos de renovables que mencionan lo ambiental de pasada. |
| REV-041 | `... AND NOT "los efectos en adultos"` | Excluye una frase literal que casi nadie escribe; no excluye nada. |
| REV-037, REV-055 | `AND NOT programación`, `AND NOT ChatGPT` | Razonables, pero conviene aplicarlos a título/resumen cuando la plataforma lo permita, no a texto completo. |

### H8. Temas amplios: tratamiento inconsistente

REV-008/009 piden aclaración, pero REV-010 («educación»), REV-011 («enfermedades»), REV-012 («tecnología y sociedad») y REV-022 («conflictos sociales») devuelven cadenas de un solo concepto genérico sin orientar. En la línea base había una sugerencia para acotar («nivel educativo, contenido, estrategia…»); ya no aparece.

### H9. Instrucciones del usuario que no se aprovechan

| Caso | Instrucción | Resultado |
| --- | --- | --- |
| REV-019 | «Scopus y Web of Science» | Cadena genérica y aviso de tipo de documento no aplicado. |
| REV-051 | «en SciELO» | Cadena genérica. |
| REV-056 | «últimos años» | Se anota como no aplicado; ni se sugiere un rango. |
| CASE-004 | «en español o portugués», «Brasil» | Sin variante en portugués; `COVID-19` sin `SARS-CoV-2` ni `coronavirus`; `Brasil` sin `Brazil`. Solo 2 variantes. |
| REV-026 | «acceso abierto» | Sin tratamiento. |

### H10. Cobertura de pruebas

Las 79 pruebas son todas en español, de un solo turno, sin typos en inglés ni portugués, y no ejercitan lo que el agente sí admite: continuidad, cambio de filtros, expresiones booleanas explícitas, prompts largos o en inglés/portugués.

---

## 4. Cambios recomendados (priorizados)

### Prioridad 0 — Corregir regresiones

**P0.1 Prohibir frases enteras en comillas.**
Añadir al validador de forma (5.1 de la ronda anterior):
- Ninguna frase entrecomillada con más de 5 palabras (4 como umbral recomendado).
- Ninguna frase entrecomillada con preposiciones de relación: *aplicado a, especialmente en, mediante, desde, para, con respecto a*.
- Ninguna frase entrecomillada igual (o casi igual) al tema completo.

Si falla, **no emitir la cadena**: reintentar el mapa con un prompt simplificado y, si vuelve a fallar, usar una **descomposición determinista** (YAKE + partir por *aplicado a / en / de la / y*), sin comillas en frases largas. Aceptación: REV-038/042/048 devuelven ≥2 grupos y no contienen frases >4 palabras.

**P0.2 Registrar por qué cae el mapa en fallback.**
Guardar en la traza: JSON inválido, truncado, cobertura insuficiente, grupos descartados. Informar la tasa de fallback por corrida. Meta: <3 % de los casos.

**P0.3 Eliminar andamiaje residual.**
Quitar de los límites de las frases: *especialmente en, desde (la/el), aplicado a, mediante, con enfoque en*. «Desde la filosofía» pasa a ser un concepto (`filosofía`) o una faceta de perspectiva disciplinar, no una frase. Palabras de relación (*causas, influencia, efectos, impacto*) siempre en grupo opcional (nunca `AND` obligatorio).

**P0.4 Separar población y región.**
Regla: adjetivos gentilicios o regionales (*latinoamericanos, colombianos, europeos*) se descomponen en `población` + `región` (`adolescentes` AND (`"América Latina"` OR `"Latin America"`)). Aceptación: CASE-003 > 0 resultados.

**P0.5 Política de exclusión coherente con lo documentado.**
- «no X» / «sin X» / «excluyendo X» como `NOT` solo si X es un concepto de un término, inequívoco, y se aplica preferentemente a título/resumen.
- «perspectiva económica y no ambiental» (REV-039): no se excluye; se pone `economía` como concepto y se sugiere al usuario filtrar por enfoque.
- Nunca `NOT` sobre una frase literal copiada del prompt (REV-041): extraer el concepto (`adultos`) o descartar.

**P0.6 Normalización de forma.**
Minúsculas salvo siglas/nombres propios; tildes obligatorias en términos del modelo (`pérdida`); eliminación de términos con baja frecuencia o híbridos.

### Prioridad 1 — Arreglar las cadenas de plataforma y su sintaxis

**P1.1 Misma estructura que la cadena general.**
Si la plataforma admite comillas y paréntesis, la cadena de plataforma debe ser la misma `amplia`/`bilingüe`/`precisa`, con la sintaxis de la plataforma. No se reparten los `OR` en cadenas separadas con mezcla de idiomas.

**P1.2 Prohibir mezcla de idiomas entre grupos en cadenas sin `OR`.**
Si hay que repartir, cada cadena debe estar en un solo idioma: toda en español o toda en inglés. Una cadena `autonomous drones AND entornos urbanos` es una cadena incorrecta, no una variante.

**P1.3 Sondas de sintaxis.**
Crear una prueba automática, por plataforma, que ejecute las mismas consultas con/sin comillas, con/sin paréntesis, con `NOT`, con truncamiento, y compare el número de resultados con valores esperados. El resultado actualiza el catálogo de sintaxis con evidencia. Dado el comportamiento observado, DOAJ merece ser la primera plataforma en probar.

**P1.4 Un único bloque de plataforma, ordenado.**
Mostrar primero una «cadena recomendada» y colapsar el resto. Máximo de 3 cadenas visibles por defecto; el resto en «ver variantes».

### Prioridad 2 — Revisión semántica de los términos

**P2.1 Taxonomía obligatoria por término.**
Pedir al modelo (y a la revisión) que clasifique cada término propuesto como uno de: `equivalente`, `traduccion`, `sigla`, `hiperonimo`, `hiponimo`, `relacionado`, `otro_sentido`. Solo `equivalente`, `traduccion` y `sigla` entran en un `OR`. El resto, como máximo, va a «temas para explorar».

**P2.2 Prueba de sustitución en contexto.**
Para cada término, preguntar al modelo si la **frase original del usuario conserva el significado** al sustituirlo. Con *«diversidad de género en [asesoramiento financiero]…»* la respuesta debería ser «no». Es una pregunta cerrada y funciona mejor con modelos pequeños que «¿es un sinónimo?».

**P2.3 Detección de polisemia a nivel de término.**
Añadir al mapa, por concepto, el campo `sentido_en_contexto` (una frase corta: «consejo = junta directiva de una empresa»). El resto de las propuestas deben ser coherentes con ese sentido. Si hay más de un sentido plausible y el contexto no lo resuelve, aclarar.

**P2.4 Política de siglas.**
- No incluir siglas de ≤2 letras por defecto (`IA`, `AR`, `MP`), salvo lista curada y siempre acompañadas del concepto.
- Las siglas de 3+ letras solo si son inequívocas en el dominio (`LCA`, `HTS` pueden pasar; `MP` no).
- Ofrecerlas como opción en la variante amplia, no en la precisa.

**P2.5 Traducción como paso obligatorio para conceptos técnicos.**
Si el concepto es un término técnico (no un nombre propio ni un término de la región), el mapa debe incluir al menos una traducción al inglés. Si el modelo no la produce, reintentar solo ese concepto con una llamada corta. Evita cadenas bilingües con grupos sin traducir.

**P2.6 Calibrar el umbral E5 con datos.**
Construir 150–300 pares etiquetados (equivalente, traducción, hiperónimo, relacionado, no relacionado) en español, inglés y portugués. Medir distribución de similitud por tipo. Elegir umbrales separados por tipo (las traducciones suelen requerir otro umbral que los sinónimos intralingües). Registrar el motivo de cada rechazo para entender los 525 rechazos.

**P2.7 Revisar términos del modelo con regla y vocabulario.**
- Rechazar automáticamente términos con tokens no vistos en ningún diccionario (`conflitos`, `desbosque`) salvo que tengan alta similitud con el original.
- Usar los vocabularios controlados (UNESCO, MeSH, AGROVOC) como **verificación adicional**: si un término del modelo coincide con una etiqueta o alias del vocabulario para el mismo concepto, subir su confianza; si coincide con una etiqueta de un concepto distinto, rechazarlo.

### Prioridad 3 — Granularidad y diversidad de variantes

**P3.1 Descomponer conceptos largos.**
Instruir al modelo y validar en código:
- Frases de ≤3 palabras con significado propio como unidad.
- Preposiciones de relación (*de, en, con, para*) separan conceptos salvo en términos fijos conocidos (*análisis de ciclo de vida, enfermedades cardiovasculares, centros de datos*).
- Si una frase supera 4 palabras, partirla o dejarla sin comillas con el `AND` de sus palabras clave.

**P3.2 Variante en inglés más visible.**
Dado que `ingles` es la más productiva (mediana 139.5, 5.6 % de ceros): generarla siempre que el tema sea técnico/científico y no haya restricción de idioma, y recomendarla como alternativa cuando la `precisa` en español devuelva poco. Hoy aparece solo en 13 casos.

**P3.3 Variante en portugués cuando proceda.**
Si el usuario menciona Brasil/Portugal/portugués, o el filtro de idioma lo incluye: generar variante `pt`. Para CASE-004 añadir también `SARS-CoV-2`, `coronavirus`, `Brazil`.

**P3.4 Variantes con sentido.**
`precisa`: 1 término canónico por concepto. `amplia`: todos los equivalentes de un idioma. `bilingüe`: combinación de ambos idiomas por grupo. Evitar variantes que solo difieran en un `OR` o que dupliquen a otra (en REV-036 `amplia` y `bilingüe` descartan facetas que `precisa` sí tiene).

### Prioridad 4 — Producto y experiencia

**P4.1 Tema muy amplio → cadena + ayuda para acotar.**
Cuando el mapa tenga un único concepto muy general (*educación, enfermedades, tecnología*), devolver la cadena y un bloque «para acotar» con 3-4 ejes (nivel/población, contexto, método, región). No solo preguntar (ya se hace en polisemia), sino orientar.

**P4.2 Adaptadores de sintaxis para motores citados por el usuario.**
Cuando el usuario nombra Scopus, Web of Science, PubMed, SciELO, Google Scholar, Redalyc, Dialnet, etc., renderizar la cadena en su sintaxis (p. ej. `TITLE-ABS-KEY(...)` en Scopus, `TS=(...)` en WoS), **aunque el catálogo no tenga revistas de ese motor**. Es independiente de «cobertura» y responde exactamente a lo que el usuario pidió. Verificar cada sintaxis antes de publicar.

**P4.3 Filtros de fecha sugeridos.**
«Últimos años» no tiene que convertirse en filtro por defecto, pero puede ofrecer una sugerencia concreta («últimos 5 años: 2022–2026»). Idem acceso abierto y tipo de documento: mostrar cómo aplicarlos en el buscador elegido.

**P4.4 Mensajes.**
El mensaje «Aquí tienes tus cadenas. No hay una plataforma específica…» aparece en 37 casos. Mantenerlo corto y mover la explicación de cobertura a un detalle desplegable.

### Prioridad 5 — Medición

Ver §6. Es la condición para que el resto de cambios sean demostrables.

---

## 5. Casos de regresión nuevos

| Caso | Fallo actual | Debe cumplirse |
| --- | --- | --- |
| REV-038 | Frase completa entre comillas | ≥3 grupos: cáncer de mama; mujeres jóvenes; América Latina (con sus equivalentes). Ninguna frase >4 palabras. |
| REV-042 | Frase completa | `aprendizaje automático` (+ `machine learning`) AND `diagnóstico médico` AND `radiología` |
| REV-048 | Frase completa | `machine learning` / `aprendizaje automático` AND `fraude financiero` (+ `financial fraud`) AND `detección` (+ `detection`) |
| REV-056 | `"especialmente en estudiantes universitarios"` | `sueño` AND `memoria` AND `estudiantes universitarios`; sugerencia de rango de años |
| CASE-003 | 0 resultados | `adolescentes` AND (`"América Latina"` OR `"Latin America"`) AND `"determinantes sociales"` AND `"salud mental"` |
| CASE-001 | 1 resultado | `"adultos mayores"` con `"personas mayores"`, `ancianos`, `"older adults"`, `elderly` |
| CASE-015 | `IA` como sinónimo de la frase completa | `ética` AND (`"inteligencia artificial"` OR `"artificial intelligence"`) AND `filosofía`; sin `"desde la filosofía"` |
| CASE-017 | `consejos` = asesoramiento | `"consejos de administración"`, `"juntas directivas"`, `"corporate boards"` |
| CASE-014 | `"reformas urbanas"` | `gentrificación` OR `gentrification`; sin términos relacionados en el `OR` |
| CASE-023 | Hiperónimos tropicales | `Amazonía` OR `Amazonia` OR `"Amazon rainforest"`; sin `"bosques tropicales"` |
| CASE-024 | `MP`, `"agua potable"` | Sin `MP`; `agua dulce` OR `freshwater` |
| CASE-004 | Sin portugués ni sinónimos de COVID | Variante `pt`; `COVID-19` OR `SARS-CoV-2` OR `coronavirus`; `Brasil` OR `Brazil` |
| REV-020, REV-034 | `causas`, `influencia` como `AND` | Facetas de relación opcionales o ausentes; variantes `amplia` y `bilingüe` presentes |
| REV-022 | `"conflitos sociales"` | Sin términos híbridos |
| REV-024 | `marina AND biodiversidad` | `"biodiversidad marina"` OR `"marine biodiversity"` |
| REV-032 | `perdida de bosques`, `desbosque` | Tildes y términos de uso real (`pérdida de bosques`, `"forest loss"`) |
| REV-039 | `AND NOT ambiental` | Sin exclusión automática; sugerencia al usuario |
| REV-041 | `NOT "los efectos en adultos"` | Sin `NOT` sobre frase literal; concepto `adultos` si se aplica |
| CASE-006, 007, 008, 009, 016, 019, 021 y 029 (cadenas DOAJ) | Cadenas con mezcla de idiomas | Cada cadena en un solo idioma; con comillas si DOAJ las admite |
| REV-010, 011, 012, 013 | Un solo concepto genérico, sin orientación | Cadena + ayuda para acotar; sin `personas`, sin `tecnología AND sociedad` aislados |
| REV-019, 051 | Cadena genérica | Renderizado para el motor nombrado (Scopus, WoS, SciELO) |

---

## 6. Medición ampliada

### 6.1 Lo que falta

La comparación actual mide conteos de resultados en DOAJ. No mide pertinencia ni recall, ni separa generales y de plataforma, ni controla el efecto de tener más cadenas por caso.

### 6.2 Métricas a añadir

| Métrica | Cómo | Objetivo |
| --- | --- | --- |
| **Pertinencia@20** | Juez LLM (modelo distinto del generador) sobre los 20 primeros títulos/resúmenes, rúbrica 0–2 | Mejorar respecto a la línea base; comparar por variante |
| **Recall de artículos conocidos** | 3–5 artículos relevantes por tema, elegidos por humano | >60 % en la variante amplia (ajustar) |
| **Banda de resultados** | % de cadenas con 10–2 000 resultados | >70 %; reducir ceros y masas (28 129 en REV-046) |
| **Cero resultados por variante y por origen** | Generales vs. de plataforma; con/sin comillas | `precisa` <15 % |
| **Primera cadena visible** | Medir solo la que ve el usuario primero, no «al menos una» | Evita el sesgo de más intentos |
| **Tasa de fallback** | % de casos que caen al texto literal | <3 % |
| **Tasa de errores semánticos** | Revisión humana de una muestra, con tipología de H3 | Bajar por ronda |
| **Cobertura de traducción** | % de grupos técnicos con término en inglés | >95 % |
| **Rechazos por motivo** | E5, revisión LLM, duplicado, idioma; por tipo de término | Informe por corrida |
| **Latencia y tokens por etapa** | p50/p95 | Documentar antes de añadir más llamadas |

### 6.3 Segundo motor de evaluación

Evaluar también contra **OpenAlex** (multilingüe, admite comillas, paréntesis y operadores booleanos; verifica la sintaxis exacta). DOAJ solo cubre revistas de acceso abierto y es muy anglófono, así que mezcla «mala cadena» con «poca cobertura».

### 6.4 Conjunto de pruebas

- Ampliar de 79 a ≥200 casos.
- Incluir prompts en **inglés y portugués**, con typos, siglas, nombres propios y fórmulas, prompts largos y expresiones booleanas explícitas.
- Incluir **conversaciones de varios turnos**: refinar tema, cambiar filtros, responder a una aclaración, cambiar de tema.
- Dividir el conjunto en `desarrollo` (se usa para iterar) y `reserva` (solo para confirmar), para no sobreajustar.
- Mantener los casos de la sección 5 como pruebas automáticas con aserciones simples (por ejemplo, «ningún operando entrecomillado con más de 4 palabras», «grupo `adultos mayores` con ≥3 equivalentes»).

### 6.5 Instrumentación

Persistir por turno: versión del prompt, mapa crudo del modelo, términos aceptados y rechazados con motivo y similitud, origen de cada término, variante emitida, cadenas finales y banderas (`fallback`, `mezcla_idiomas`, `frase_larga`). Es lo que permite diagnosticar sin releer 264 cadenas a mano.

---

## 7. Cambios sugeridos en `concept_map.md` (prompt)

Sin haber visto el prompt, estas son las reglas que añadiría o reforzaría, con ejemplos negativos:

1. **Un concepto = una cabeza nominal con sus modificadores mínimos.** Ejemplo malo: `"confianza en el comercio electrónico"`; bueno: `confianza` + `"comercio electrónico"`.
2. **Población y región son conceptos distintos.** Ejemplo malo: `"adolescentes latinoamericanos"`; bueno: `adolescentes` + `"América Latina"`.
3. **No son sinónimos**: términos más amplios, más específicos, relacionados, causas, consecuencias o disciplinas vecinas. Dar ejemplos del propio dataset (`plataformas digitales` ≠ `redes sociales`; `agua potable` ≠ `agua dulce`; `reformas urbanas` ≠ `gentrificación`).
4. **Indica el sentido del concepto en la frase** antes de proponer sinónimos (campo `sentido_en_contexto`).
5. **Traducción al inglés obligatoria** para términos técnicos; no dejar grupos sin traducir.
6. **Sin siglas de 1–2 letras.** Solo siglas de uso consolidado y de 3+ letras.
7. **No incluir preposiciones o palabras de relación** (*desde, especialmente en, aplicado a, causas, efectos, influencia*) dentro de frases. Las palabras de relación van en `modificadores_relacion`.
8. **Formato:** minúsculas salvo siglas y nombres propios; con tildes.
9. **Ejemplos few-shot negativos** (salida incorrecta + por qué) además de los positivos.
10. **Auto-chequeo final** en el propio JSON: `grupos_sin_traduccion`, `frases_largas`, `terminos_dudosos`, para que el código decida si reintentar.

---

## 8. Hoja de ruta propuesta

| Fase | Contenido | Duración orientativa | Criterio de salida |
| --- | --- | --- | --- |
| **A. Regresiones** | P0.1–P0.6, instrumentación mínima (P0.2, 6.5) | 3–5 días | REV-038/042/048/056 resueltos; ninguna frase >4 palabras; tasa de fallback medida |
| **B. Plataformas** | P1.1–P1.4 | 3–5 días | Sin cadenas con mezcla de idiomas; sondas de sintaxis de DOAJ; ≤3 cadenas visibles por defecto |
| **C. Medición** | Juez de pertinencia, OpenAlex, conjunto ampliado, métricas de 6.2 | 1–2 semanas (en paralelo con A y B) | Línea base de pertinencia y recall publicada |
| **D. Calidad semántica** | P2.1–P2.7, cambios de prompt de §7 | 1–2 semanas | Bajan los errores de tipo H3 en la muestra revisada; rechazos explicados por motivo |
| **E. Granularidad y variantes** | P3.1–P3.4 | 1 semana | `precisa` con <15 % de ceros; variante en inglés y portugués donde proceda |
| **F. Producto** | P4.1–P4.4 | 1–2 semanas | Ayuda para acotar; adaptadores a motores nombrados |
| **G. Modelo y avanzado** | Modelo mayor sobre el paso del mapa, LoRA, refinamiento guiado por recuperación, análisis de contribución | Posterior | Decisión documentada con datos de C |

Orden recomendado: **A → (B y C en paralelo) → D → E → F → G**. Sin C, nada de lo posterior es demostrable.

---

## 9. Riesgos y cautelas

| Riesgo | Mitigación |
| --- | --- |
| Endurecer la revisión reduce aún más los términos (ya hay 64 % de rechazo) | Medir antes y después con recall y pertinencia; rechazar con taxonomía, no solo con umbral; reparar (reintentar un concepto) en lugar de descartar |
| Más llamadas al modelo → más latencia | Medir latencia por etapa; usar llamadas cortas por concepto; caché; considerar paralelizar |
| Sobreajustar a los 79 casos | Conjunto de reserva y ampliación de casos |
| Sondas de sintaxis dependen de APIs externas | Ejecutarlas como pruebas programadas, no en el camino del chat; guardar el resultado en el catálogo |
| Adaptadores de motor (Scopus, WoS) con sintaxis incorrecta | Documentar la fuente oficial por motor; marcar cada plantilla con versión y fecha; prueba manual con un caso |
| DOAJ no refleja el comportamiento general | Añadir OpenAlex; no decidir solo con DOAJ |
| Medir con juez LLM introduce sesgo | Usar un modelo distinto del generador, muestrear y contrastar con revisión humana |

---

## 10. Qué conservar tal como está

- La estructura `precisa / amplia / bilingüe` (aunque con ajustes en cuándo emitir cada una).
- Frases entre comillas en las cadenas generales.
- La política de aclaración por polisemia (REV-008/009/043/044).
- El desacoplamiento de la cadena respecto de la cobertura del catálogo (23 → 7 estados `informacion_insuficiente`).
- Justificaciones breves.
- Corrección de jerga y typos (REV-046, REV-047).
- La separación de edades (REV-040) y la sugerencia de filtro en lugar de operando literal.

---

## 11. Resumen en una frase

El mapa de conceptos resolvió los problemas estructurales; ahora la prioridad es **evitar los fallbacks que generan frases enteras, endurecer la revisión semántica de los términos (sinónimos reales, sentido correcto, traducción completa), descomponer mejor los conceptos, corregir las cadenas de plataforma, y medir pertinencia y recall con un segundo motor** antes de pensar en cambiar de modelo.
