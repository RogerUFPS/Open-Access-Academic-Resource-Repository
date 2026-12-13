# Evaluación de calidad de las cadenas de búsqueda generadas por el agente

## 1. Propósito

Este documento reúne las observaciones sobre las cadenas de búsqueda generadas a partir de los prompts del agente. El objetivo es identificar errores de estructura booleana, extracción de conceptos, traducción, cobertura terminológica y fidelidad a la intención del usuario, y convertirlos en criterios concretos de mejora.

**Fuente evaluada:** `respuestas-modal.md` — 79 casos: 30 del dataset original (`CASE-001` a `CASE-030`) y 49 casos de revisión (`REV-008` a `REV-056`).

La evaluación se centra en la calidad de las cadenas. No presupone que una cadena sea buena únicamente porque contenga operadores booleanos ni que una cadena sea mala únicamente por ser breve: se valora si representa con precisión la intención del usuario y si ofrece una estrategia de búsqueda académica útil.

## 2. Hallazgos generales del informe

El archivo fuente presenta el siguiente resumen cuantitativo:

| Colección | Casos | Con cadena | Con cadena de ≥8 términos | Sin cadena | Error técnico |
|---|---:|---:|---:|---:|---:|
| Dataset original | 30 | 30 | 0 | 0 | 0 |
| Casos de revisión | 49 | 46 | 1 | 3 | 0 |

El propio informe aclara que el conteo se hace sobre expresiones temáticas antes de aplicar filtros y que «sin cadena» incluye solicitudes de aclaración. Por tanto, estas cifras describen la extensión reportada, pero **no constituyen por sí solas una evaluación de pertinencia**.

### Conclusión general

El problema principal es que la generación suele producir cadenas demasiado literales, cortas y con poca expansión terminológica. En varios casos, el agente copia expresiones del prompt en lugar de transformarlas en conceptos de búsqueda. En otros, utiliza operadores de manera incompleta o conserva conectores y palabras gramaticales que no representan conceptos útiles.

También se observa una traducción parcial: el agente traduce uno o dos conceptos al inglés, pero deja el resto en español. Esto impide que las variantes bilingües amplíen de manera consistente la recuperación de literatura.

## 3. Criterios para evaluar una cadena

### 3.1. Estructura booleana

Las cadenas deben emplear correctamente operadores booleanos (`AND`, `OR` y, cuando corresponda, `NOT`) y paréntesis para agrupar conceptos y sinónimos. No basta con concatenar palabras ni con conservar las conjunciones del lenguaje natural.

- `OR` debe agrupar sinónimos, variantes terminológicas y equivalencias idiomáticas de un mismo concepto.
- `AND` debe relacionar los conceptos diferentes que delimitan el tema.
- `NOT` debe expresar exclusiones solicitadas por el usuario, siempre que la exclusión sea clara y que la plataforma admita esa sintaxis.
- Los paréntesis deben reflejar la precedencia lógica y agrupar las alternativas correctamente.

**Criterio del proyecto:** toda cadena generada debe contar con una estructura booleana explícita, salvo que el sistema solicite una aclaración y todavía no deba generar una búsqueda. No se debe forzar un operador que altere el significado de la consulta.

### 3.2. Extracción y normalización de conceptos

El agente debe identificar los conceptos centrales, no copiar la frase completa. Debe eliminar o transformar palabras gramaticales que no aporten significado de búsqueda, como «desde», «con», «para», «especialmente», «sus», artículos y conjunciones que provienen del lenguaje natural.

La normalización también debe corregir errores ortográficos y expresiones coloquiales. Por ejemplo, «celu» debe convertirse en términos como «teléfono móvil», `smartphone` o `mobile phone`, según el contexto.

### 3.3. Sinónimos y expansión terminológica

Cada concepto principal debe ampliarse con sinónimos, variantes de escritura y términos académicos equivalentes cuando sean pertinentes. La expansión debe ser semántica, no una acumulación arbitraria de palabras.

### 3.4. Equivalencias en español e inglés

Cuando se generen variantes bilingües, deben traducirse **todos los conceptos relevantes**, no solamente uno. Los términos equivalentes de cada concepto deben agruparse con `OR`.

No es recomendable generar búsquedas separadas que cambian un solo término mientras mantienen los demás en otro idioma, a menos que exista una razón específica de cobertura de la plataforma.

### 3.5. Fidelidad a la intención y a las restricciones

La cadena debe representar las condiciones que el usuario haya indicado: población, ubicación, disciplina, tipo de fenómeno, periodo, idioma, exclusiones o preferencia de plataforma. Si una restricción no puede aplicarse, debe señalarse de forma clara; no debe afirmarse que fue aplicada si no aparece en la expresión ni en un filtro efectivo.

### 3.6. Extensión adecuada

Las cadenas observadas suelen ser demasiado cortas. Como objetivo orientativo, se puede buscar una cadena con varios bloques conceptuales y un conjunto más amplio de términos relevantes. Un rango habitual de **8 a 12 expresiones temáticas** puede servir como referencia para consultas que lo permitan, pero no debe convertirse en una regla mecánica: un tema muy específico puede requerir menos y una consulta amplia puede necesitar más.

La meta no es añadir palabras para alcanzar un número, sino ampliar de forma justificada los conceptos, sinónimos y equivalencias.

### 3.7. Pertinencia y control de ruido

No deben incorporarse términos que no estén respaldados por el prompt o por una relación conceptual clara. Tampoco deben añadirse palabras ambiguas o excesivamente generales cuando no ayuden a delimitar el objeto de estudio.

### 3.8. Variantes por plataforma y consistencia

Si el agente genera varias cadenas para distintas plataformas, todas deben conservar la intención, las equivalencias necesarias y las restricciones del usuario. No puede ocurrir que una cadena genérica aplique una exclusión y las cadenas específicas la omitan.

---

## 4. Casos del dataset original que requieren mejora

### 4.1. Problemas graves de estructura o transformación

| Caso | Cadena observada | Justificación |
|---|---|---|
| **CASE-004** | `covid-19 y atencion primaria en brasil en español o portugues` | No construye una expresión booleana. Conserva `y` y `o` como texto del prompt y no agrupa las alternativas de idioma. Debe separar el tema principal y las variantes en español y portugués mediante operadores y paréntesis. |
| **CASE-010** | `analisis de ciclo de vida de paneles solares fotovoltaicos` | Reproduce prácticamente todo el prompt y no incluye operador booleano. No separa los conceptos —análisis de ciclo de vida, paneles solares y tecnología fotovoltaica— ni presenta sinónimos o equivalencias. |
| **CASE-015** | `etica de la inteligencia artificial AND desde la filosofia` | Conserva la construcción «desde la filosofía», propia del lenguaje natural. La perspectiva filosófica debería expresarse mediante conceptos disciplinares como filosofía o filosofía de la tecnología y relacionarse con ética e inteligencia artificial. |
| **CASE-026** | `superconductores de alta temperatura` | No contiene operadores booleanos ni alternativas terminológicas. Se limita a reproducir el tema y no ofrece una estrategia de búsqueda expandida. |

### 4.2. Problemas de términos innecesarios o extracción literal

| Caso | Cadena observada | Justificación |
|---|---|---|
| **CASE-008** | `con alta conductividad ionica AND baterias de estado solido` | La cadena comienza con «con», una preposición que no aporta un concepto de búsqueda. Es evidencia de extracción demasiado literal del prompt. Conviene conservar los conceptos «alta conductividad iónica» y «baterías de estado sólido» sin el conector. |

### 4.3. Traducción parcial y expansión insuficiente

| Caso | Cadenas observadas | Justificación |
|---|---|---|
| **CASE-002** | `inteligencia artificial AND diagnostico por imagen de cancer de mama`; `artificial intelligence AND diagnostico por imagen de cancer de mama`; `(inteligencia artificial OR artificial intelligence) AND diagnostico por imagen de cancer de mama` | Solo se traduce inteligencia artificial. Los demás conceptos permanecen en español incluso en las variantes en inglés. La cadena genérica agrupa una equivalencia, pero no desarrolla alternativas para diagnóstico por imagen ni cáncer de mama. |
| **CASE-003** | `determinantes sociales AND salud mental AND latinoamericanos AND adolescentes`; `determinantes sociales AND mental health AND latinoamericanos AND adolescentes`; `determinantes sociales AND (salud mental OR mental health) AND adolescentes AND latinoamericanos` | Se traduce únicamente «salud mental» en algunas variantes. Faltan equivalencias para determinantes sociales, adolescentes y población latinoamericana. La cadena genérica solo resuelve una parte de la cobertura bilingüe. |
| **CASE-020** | `marketing digital AND estudio de caso AND pymes`; `marketing digital AND case studies AND pymes` | Se traduce «estudio de caso», pero «pymes» permanece sin equivalencia en inglés. Las variantes bilingües no son completas ni consistentes. |
| **CASE-021** | `cambio climatico AND arrecifes de coral AND biodiversidad`; `climate change AND arrecifes de coral AND biodiversidad`; `cambio climatico AND arrecifes de coral AND biodiversity` | Cada variante traduce solo una parte de los conceptos. No existe una estrategia bilingüe completa para cambio climático, arrecifes de coral y biodiversidad. |
| **CASE-023** | `servicios ecosistemicos AND conservacion de la amazonia`; `ecosystem services AND conservacion de la amazonia` | La variante inglesa solo traduce servicios ecosistémicos. «Conservación de la Amazonía» permanece en español. Faltan equivalencias completas y una expansión terminológica pertinente. |
| **CASE-024** | `agua dulce AND vectores de contaminantes AND microplasticos`; `freshwater AND vectores de contaminantes AND microplasticos` | La traducción de `freshwater` es parcial. No se traducen «vectores de contaminantes» ni «microplásticos», por lo que la segunda cadena mezcla idiomas sin una estrategia uniforme. |

### 4.4. Cadenas que necesitan mayor desarrollo terminológico

| Caso | Cadena observada | Justificación |
|---|---|---|
| **CASE-006** | `control de drones autonomos AND entornos urbanos` | Contiene una relación básica entre dos conceptos, pero no amplía términos como drones autónomos, vehículos aéreos no tripulados, control autónomo o entornos urbanos. Requiere expansión, aunque la estructura con `AND` no es por sí misma incorrecta. |
| **CASE-007** | `eficiencia energetica AND refrigeracion liquida AND centros de datos` | La estructura relaciona los tres conceptos principales, pero la consulta sigue siendo limitada y no incorpora equivalentes o variantes como *data centers*, *liquid cooling* y *energy efficiency*. Se recomienda ampliarla sin cambiar la intención original. |
| **CASE-011** | `redes sociales AND polarizacion politica AND jovenes` | Tiene una estructura básica válida, pero no incluye equivalencias en inglés ni alternativas terminológicas para polarización política, jóvenes o plataformas sociales. Requiere ampliación. |
| **CASE-012** | `memoria historica AND colombia AND posconflicto` | Los conceptos centrales están presentes, pero faltan sinónimos y equivalencias como memoria colectiva, memoria del conflicto y *post-conflict*. La cadena puede ganar cobertura sin perder el foco geográfico. |
| **CASE-013** | `literatura latinoamericana del siglo xx AND representacion de la mujer`; `representacion de la mujer AND literatura latinoamericana del siglo xx` | **Precisión importante:** esta cadena no contiene una sola palabra; contiene dos expresiones conceptuales. El problema real es que es literal y poco expandida: no incluye variantes de representación femenina, estudios de género, autoras, literatura del siglo XX ni equivalencias en inglés. |
| **CASE-014** | `barrios historicos AND cohesion social AND gentrificacion` | Tiene tres conceptos y operadores, pero carece de equivalencias y sinónimos relevantes para cohesión social, barrios históricos y gentrificación. Es una cadena funcional básica, no una estrategia completa. |
| **CASE-018** | `comportamiento del consumidor AND confianza en el comercio electronico` | La cadena recoge el tema, pero no presenta alternativas como conducta del consumidor, confianza digital, comercio electrónico o *consumer behavior* y *e-commerce trust*. Necesita expansión. |
| **CASE-019** | `finanzas descentralizadas AND inclusion financiera` | Tiene dos conceptos relacionados, pero no incluye equivalencias en inglés ni variantes como DeFi, servicios financieros digitales o acceso financiero, siempre que sean pertinentes al alcance de la investigación. |
| **CASE-027** | `materia oscura AND fisica de particulas` | Contiene `AND`, pero no amplía las expresiones ni incluye equivalencias en inglés como *dark matter* y *particle physics*. Requiere una cobertura terminológica más completa. |
| **CASE-029** | `realidad aumentada AND arte interactivo` | La estructura es básica y carece de equivalencias y términos relacionados como *augmented reality*, arte digital e interacción. Conviene desarrollar los conceptos sin desviar el tema. |
| **CASE-030** | `videojuegos educativos AND diseño centrado en el usuario`; `diseño centrado en el usuario AND videojuegos educativos` | Las expresiones son pertinentes, pero se limitan a dos bloques temáticos. Faltan equivalencias en inglés y variantes relacionadas con diseño de interacción, experiencia de usuario y aprendizaje basado en juegos. |

**Nota de evaluación:** los casos de esta sección no son todos errores sintácticos. Algunos tienen una estructura booleana aceptable, pero no alcanzan el nivel de expansión, consistencia bilingüe y cobertura que se espera del generador.

---

## 5. Casos de revisión que requieren mejora

### 5.1. Cadenas demasiado cortas, genéricas o ambiguas

| Caso | Cadena observada | Justificación |
|---|---|---|
| **REV-008** | `agua`; `water`; `(agua OR water)` | Las cadenas específicas son palabras aisladas. La genérica sí agrupa equivalencias, pero el tema queda indeterminado y no se desarrolla con conceptos relacionados. Además, se sugieren términos como «Reología», «Hielo» y «Flujo» sin una conexión suficientemente clara con la intención amplia del prompt. Sería preferible pedir una delimitación o generar una estrategia exploratoria claramente etiquetada. |
| **REV-010** | `educacion`; `education`; `(educacion OR education)` | La cadena genérica incorpora una equivalencia bilingüe, pero sigue siendo demasiado general. No desarrolla dimensiones como enseñanza, aprendizaje, educación superior o prácticas pedagógicas. |
| **REV-011** | `enfermedades` | Una sola palabra es insuficiente y ambigua. El agente debería pedir una delimitación por tipo de enfermedad, población o enfoque, o explicar que la búsqueda es exploratoria. |
| **REV-015** | `energias renovables` | La consulta es demasiado básica y no incluye sinónimos ni equivalencias. Además, la pregunta principal solicita identificar bases de datos, mientras que la respuesta se limita a proporcionar una cadena: no resuelve completamente la intención del usuario. |
| **REV-016** | `que hablen sobre enfermedades cardiovasculares` | Conserva la expresión conversacional «que hablen sobre». Debe extraer el concepto «enfermedades cardiovasculares», ampliarlo con términos equivalentes y no convertir la frase completa del usuario en una consulta. |
| **REV-018** | `seguridad informatica` | Es una cadena excesivamente básica. No incluye ciberseguridad, seguridad de la información, protección de sistemas ni equivalencias en inglés. |
| **REV-019** | `robotica educativa` | Se limita a repetir el tema, aunque el usuario solicita artículos indexados en Scopus y Web of Science. Faltan equivalencias como *educational robotics* y *educational robots*; también debe conservarse la preferencia de indexación en la selección de fuentes o filtros disponibles. |
| **REV-022** | `conflictos sociales` | Repite literalmente el tema y no ofrece sinónimos ni conceptos relacionados que permitan explorar las diferentes dimensiones de los conflictos sociales. |
| **REV-026** | `videojuegos` | La búsqueda es demasiado amplia y no desarrolla el concepto. El usuario expresa preferencia por artículos de acceso abierto, que debe conservarse en los filtros o en la selección de fuentes cuando sea posible. |
| **REV-030** | `resistencia bacteriana` | La cadena repite el tema y omite equivalencias relevantes como *antimicrobial resistance* y resistencia a los antimicrobianos. Tampoco se amplían los conceptos pese a que el usuario solicita información científica y actualizada. |
| **REV-043** | `bancos` | Es un término ambiguo que puede referirse a entidades financieras, bancos de sangre, bancos de datos u otros objetos. En vez de generar una búsqueda genérica, el agente debería solicitar una aclaración sobre el significado de «bancos». |
| **REV-044** | `jaguares` | Es una palabra aislada y no desarrolla el objeto de estudio. Podrían contemplarse, según el enfoque, el nombre científico, conservación, hábitat, ecología y biodiversidad. Si el enfoque no está claro, también puede solicitarse una aclaración. |

### 5.2. Copia del lenguaje natural y términos innecesarios

| Caso | Cadena observada | Justificación |
|---|---|---|
| **REV-033** | `para tratar aguas residuales industriales AND uso de microorganismos`; `para tratar agua residual industriales AND uso de microorganismos` | Conserva «para tratar» y «uso de» como fragmentos gramaticales. La segunda variante además presenta una construcción incorrecta («agua residual industriales»). Debe normalizarse a conceptos como microorganismos, tratamiento biológico y aguas residuales industriales. |
| **REV-036** | `efectos psicologicos AND y sociales y economicos del desempleo juvenil` y variantes similares | Conserva la conjunción `y` dentro de la expresión y no separa adecuadamente las dimensiones psicológica, social y económica. Cada dimensión debe representarse como concepto y agruparse correctamente. |
| **REV-038** | `cancer de mama AND mujeres jovenes AND especialmente en america latina` | «Especialmente en» es una construcción del lenguaje natural, no un concepto. La ubicación debe expresarse como el concepto geográfico «América Latina» y relacionarse con cáncer de mama y mujeres jóvenes. |
| **REV-039** | `energias renovables desde una perspectiva economica y no ambiental` | Reproduce casi literalmente el prompt. «Desde una perspectiva» no aporta un término de búsqueda. La dimensión económica debe convertirse en conceptos específicos y la exclusión del enfoque ambiental debe expresarse de manera consistente, si corresponde y si la plataforma admite `NOT`. |
| **REV-041** | `efectos de la contaminacion del aire AND niños`; `efectos de la contaminacion del aire AND niños AND NOT los efectos en adultos` | La primera variante omite la exclusión solicitada. La segunda construye `NOT` con la frase «los efectos en adultos», en lugar de identificar claramente el concepto o población que se quiere excluir. Debe normalizarse y aplicar la exclusión de forma coherente en todas las variantes. |
| **REV-045** | `ia AND y sus efectos AND niños` | Conserva `y` y «sus efectos», que no son conceptos suficientemente definidos. «IA» también debería normalizarse a «inteligencia artificial» y `artificial intelligence`; además, se debe identificar qué dimensión de los efectos se está buscando, o solicitar más contexto si es necesario. |
| **REV-046** | `calentamiento global AND sus concecuencias`; `calentamiento de la tierra AND sus concecuencias`; `global warming AND sus concecuencias` | «Sus» no aporta valor temático y «concecuencias» contiene un error ortográfico. «Consecuencias» es demasiado general si no se traduce en dimensiones o impactos pertinentes. La variante en inglés deja el resto de la expresión en español. |
| **REV-047** | `uso del celu AND estudiantes` | «Celu» es coloquial. Debe normalizarse a teléfono móvil, smartphone o *mobile phone*. Además, conviene desarrollar el impacto o los efectos sobre los estudiantes. |
| **REV-054** | `efectos negativos AND y positivos de la energia nuclear` | La cadena conserva la conjunción `y` y no diferencia correctamente las dos dimensiones. Los efectos positivos y negativos deben agruparse como alternativas o conceptos según la lógica de la búsqueda. |

### 5.3. Expansión insuficiente, traducción parcial o sinónimos mal agrupados

| Caso | Cadenas observadas | Justificación |
|---|---|---|
| **REV-012** | `impacto de la tecnologia AND sociedad` | Se limita a separar dos fragmentos del prompt. Faltan equivalencias como impacto tecnológico, sociedad, cambio social y sus expresiones en inglés. |
| **REV-013** | `efectos del estres AND personas` | «Personas» es demasiado genérico y no se amplía el concepto de estrés ni las dimensiones de sus efectos. La cadena no incorpora equivalencias en inglés. |
| **REV-017** | `uso de la inteligencia artificial AND medicina` | Conserva «uso de», no amplía aplicaciones o campos médicos y no incorpora equivalencias completas como `artificial intelligence` y `medicine`. |
| **REV-020** | `desercion universitaria AND causas` | «Causas» es muy genérico. Faltan variantes como abandono universitario, abandono estudiantil, deserción en educación superior y *student dropout*. |
| **REV-021** | `salud mental AND alimentacion`; `mental health AND alimentacion`; `alimentacion AND (salud mental OR mental health)` | La cadena genérica agrupa correctamente dos equivalencias para salud mental, pero no traduce alimentación. La estrategia bilingüe queda incompleta. |
| **REV-023** | `evolucion del aprendizaje automatico`; `evolucion del aprendizaje de maquina`; `evolucion del machine learning` | Se generan variantes separadas, sin operadores ni agrupación de equivalencias. Las alternativas de aprendizaje automático deberían agruparse con `OR` y relacionarse con evolución mediante `AND`. |
| **REV-024** | `(biodiversidad OR biodiversity) AND marina` | «Marina» queda aislada, cuando el concepto es biodiversidad marina. Debe construirse la expresión completa en ambos idiomas, por ejemplo, «biodiversidad marina» y *marine biodiversity*. |
| **REV-025** | `ansiedad AND adolescentes` | La estructura básica es válida, pero no incluye equivalencias como *anxiety* y *adolescents*, ni otras variantes académicas relevantes. Requiere expansión. |
| **REV-027** | `efectos de la migracion AND economia` | Conserva «efectos de» y utiliza economía de manera muy general. Faltan conceptos como impacto económico de la migración, migración laboral, economía local y equivalencias en inglés, según el alcance. |
| **REV-028** | `impacto de las redes sociales AND autoestima` | La estructura es funcional, pero no amplía términos como *social media*, *self-esteem* o autoconcepto. La cadena se queda en una representación literal del prompt. |
| **REV-029** | `avances AND nanotecnologia`; `avances AND nanotechnology` | «Avances» es genérico y las variantes traducen solamente nanotecnología. Conviene precisar qué avances o aplicaciones se investigan y completar las equivalencias terminológicas. |
| **REV-032** | `cambio climatico AND deforestacion AND biodiversidad`; variantes con traducciones parciales | Se traducen conceptos por separado, pero las cadenas no ofrecen una variante bilingüe completa de los tres conceptos: cambio climático, deforestación y biodiversidad. |
| **REV-034** | Variantes con `influencia de la cultura organizacional`, `productividad` o `productivity`, y `empleados` | La cadena genérica agrupa productividad/productivity, pero las variantes anteriores son traducciones parciales. También faltan equivalencias para empleados, clima laboral o rendimiento de los trabajadores, si son pertinentes. La variante genérica es mejor que las demás y no debe evaluarse como si todas fueran igual de deficientes. |
| **REV-035** | Variantes específicas mezclan `data protection` o `data privacy` con `ciberseguridad`, `privacidad` y `aplicaciones moviles` | La cadena genérica contiene una agrupación más completa: `(proteccion de datos OR data protection OR data privacy OR data security)`. Sin embargo, las variantes anteriores traducen parcialmente los conceptos. Conviene mantener una estructura consistente en todas las plataformas. |
| **REV-040** | `impacto de las redes sociales AND salud mental de adolescentes entre 13 y 18 años` | La cadena conserva una frase extensa de población y edad sin organizarla por bloques conceptuales. Debe separar redes sociales, salud mental y adolescentes, y representar el rango de edad como una condición de población. También faltan equivalencias en inglés. |
| **REV-042** | Variantes con `especialmente en radiologia` y `aplicado al diagnostico medico`; cadena genérica con tres expresiones para aprendizaje automático | «Especialmente en» se conserva literalmente y no aporta valor. La cadena genérica agrupa de forma adecuada las variantes de aprendizaje automático, pero debe mejorar la expresión de diagnóstico médico y radiología y traducir todos los bloques de forma coherente. |
| **REV-048** | `machine learning AND aplicado a la deteccion de fraudes financieros`; `aprendizaje automatico AND aplicado a la deteccion de fraudes financieros`; `aprendizaje de maquina AND aplicado a la deteccion de fraudes financieros` | Se generan tres variantes separadas sin agrupar los sinónimos mediante `OR`. «Aprendizaje de máquina» es una traducción menos natural que «aprendizaje automático». Debe construirse una sola estrategia coherente, con las equivalencias agrupadas y el concepto de detección de fraude financiero. |
| **REV-049** | `opinion publica AND impacto de las fake news`; `public opinion AND impacto de las fake news` | Se traduce «opinión pública», pero no se traduce «impacto de las fake news». Faltan equivalencias como noticias falsas, desinformación, *fake news* y *misinformation*. |
| **REV-056** | `(sueño OR sleep) AND la memoria AND estudiantes universitarios` | Solo se agrupa la equivalencia de sueño. Se conserva el artículo «la» y faltan equivalencias para memoria y estudiantes universitarios. Tampoco se incorpora la condición temporal solicitada; si la plataforma no puede aplicarla en la cadena, debe reflejarse mediante un filtro o indicarse como no aplicado. |

### 5.4. Incumplimiento de restricciones o preferencias del usuario

| Caso | Problema | Justificación |
|---|---|---|
| **REV-026** | Preferencia por acceso abierto | La cadena `videojuegos` no expresa la preferencia. En el archivo se indica que el filtro «Preferencia de acceso abierto» no fue aplicado. Debe distinguirse entre el concepto temático y el filtro de acceso abierto, pero la preferencia no debe perderse. |
| **REV-037** | Exclusión de programación | La cadena genérica incluye `NOT programacion`, pero las variantes específicas de DOAJ no aplican la exclusión. Las distintas cadenas deben respetar la misma restricción, o explicar claramente por qué no puede aplicarse. |
| **REV-051** | Preferencia por SciELO | La expresión booleana `(inteligencia artificial OR artificial intelligence) AND (educacion OR education)` está razonablemente construida. El problema no es la sintaxis de la cadena, sino que la respuesta no refleja adecuadamente la preferencia explícita del usuario por SciELO y entrega una búsqueda genérica. |
| **REV-055** | Exclusión de ChatGPT | El usuario solicita investigaciones sobre inteligencia artificial en educación, pero excluye ChatGPT. Ninguna de las cadenas específicas para DOAJ aplica `NOT ChatGPT`. La justificación reconoce que la exclusión no fue aplicada. Es un incumplimiento directo de una condición explícita del usuario. |

### 5.5. Casos en los que no conviene penalizar la generación

No todos los casos sin cadena deben considerarse fallos. Cuando el prompt no delimita el tema o presenta una ambigüedad real, pedir una aclaración puede ser la respuesta correcta.

- **REV-050:** el usuario todavía no sabe qué aspecto de la ingeniería quiere investigar; el agente pide concretar el área.
- **REV-052:** el usuario duda entre psicología y medicina; el agente pregunta qué disciplina desea utilizar.
- **REV-053:** el usuario no sabe si inteligencia artificial, machine learning y redes neuronales son lo mismo; el agente solicita aclarar si busca cada tema por separado o su relación.

Estos casos muestran un comportamiento adecuado de aclaración y no deben penalizarse solamente por no producir una cadena.

También hay cadenas que presentan una estructura razonable y deben evaluarse por sus limitaciones específicas, no marcarse como completamente incorrectas:

- **REV-009:** `(contaminacion OR contaminacion ambiental OR contaminacion medioambiental OR pollution)` tiene una agrupación de sinónimos con `OR`. El tema es amplio, pero la estructura no es un fallo por sí misma.
- **REV-014:** `(cambio climatico OR climate change)` agrupa equivalencias en dos idiomas. La petición de artículos científicos aparece separada en filtros no aplicados; el problema, si se evalúa, corresponde al filtro documental, no necesariamente a la cadena temática.
- **REV-031:** la última cadena genérica es amplia y está bien agrupada: `(inteligencia artificial OR artificial intelligence) AND (educacion OR education) AND (rendimiento academico OR rendimiento escolar OR rendimiento del estudiante OR rendimiento estudiantil OR academic achievement OR academic performance)`. Las primeras variantes son parciales, pero la cadena final constituye un ejemplo favorable.
- **REV-034:** la cadena genérica agrupa productividad/productivity. El defecto se concentra en las variantes previas y en la traducción incompleta de otros conceptos.
- **REV-035:** la cadena genérica organiza de forma razonable las equivalencias de protección de datos y seguridad. Las variantes previas siguen siendo inconsistentes.
- **REV-037:** la cadena genérica sí incorpora la exclusión de programación. El incumplimiento ocurre en las cadenas específicas de plataforma.

---

## 6. Ejemplo de mejora de una cadena

**Prompt:** «Impacto de las redes sociales en la salud mental de adolescentes».

**Cadena básica:**

```text
redes sociales AND salud mental AND adolescentes
```

**Cadena más desarrollada:**

```text
("redes sociales" OR "social media" OR "social networking sites")
AND
("salud mental" OR "mental health" OR "bienestar psicológico" OR "psychological well-being")
AND
(adolescentes OR jóvenes OR adolescents OR teenagers)
AND
(impacto OR efectos OR influencia OR impact OR effects)
```

La segunda versión mejora la cobertura porque:

1. Agrupa variantes y equivalencias del concepto de redes sociales.
2. Amplía salud mental con expresiones académicas relacionadas.
3. Incluye equivalencias en inglés y español para la población.
4. Explicita el concepto de impacto, que estaba implícito en la relación del prompt.
5. Utiliza `OR` dentro de cada bloque y `AND` para relacionar los bloques.

La expansión debe mantenerse dentro del alcance solicitado: no se deben añadir términos que cambien la pregunta o introduzcan conceptos no respaldados.

## 7. Recomendaciones para mejorar el prompt del agente

Se recomienda incluir instrucciones explícitas para que el agente:

1. **Identifique los conceptos centrales** del prompt antes de construir la cadena.
2. **Elimine el lenguaje conversacional y los conectores gramaticales** que no tengan valor de búsqueda.
3. **Genere sinónimos y variantes terminológicas** para cada concepto relevante.
4. **Incluya equivalencias en español e inglés de manera completa**, no parcial.
5. **Agrupe sinónimos con `OR`** y conecte conceptos principales con `AND`.
6. **Use paréntesis para controlar la lógica** de las expresiones y evitar ambigüedades.
7. **Aplique `NOT` cuando exista una exclusión explícita**, de manera consistente en las diferentes variantes y solo cuando la sintaxis de la plataforma lo permita.
8. **Conserve población, edad, ubicación, periodo y disciplina** cuando formen parte del alcance de la consulta.
9. **No invente términos relacionados** únicamente para aumentar la longitud. Toda expansión debe ser pertinente y justificable.
10. **Genere cadenas suficientemente desarrolladas**, usando como referencia orientativa entre 8 y 12 expresiones temáticas cuando el tema lo permita.
11. **Evite duplicados y variantes redundantes** que solo cambien el idioma de una palabra y dejen los demás conceptos sin traducir.
12. **Mantenga coherencia entre la cadena genérica y las cadenas específicas de cada plataforma**.
13. **Solicite aclaraciones cuando el tema sea ambiguo**, en vez de generar términos genéricos que puedan recuperar resultados irrelevantes.
14. **Verifique la cadena antes de entregarla**, comprobando sintaxis, fidelidad al prompt, traducciones, sinónimos, restricciones y pertinencia.

## 8. Lista de verificación de calidad

Antes de entregar una cadena, el agente debería verificar:

- [ ] ¿Se identificaron correctamente los conceptos principales del prompt?
- [ ] ¿Se eliminaron expresiones conversacionales y palabras gramaticales innecesarias?
- [ ] ¿La cadena utiliza operadores booleanos de forma explícita y correcta?
- [ ] ¿Los sinónimos y equivalencias de cada concepto están agrupados con `OR`?
- [ ] ¿Los conceptos diferentes están relacionados mediante `AND`?
- [ ] ¿Los paréntesis representan correctamente la lógica de la consulta?
- [ ] ¿Las equivalencias en español e inglés están completas y son naturales?
- [ ] ¿Se conservaron las poblaciones, ubicaciones, periodos y disciplinas relevantes?
- [ ] ¿Se aplicaron las exclusiones solicitadas o se informó claramente que no fue posible hacerlo?
- [ ] ¿Todas las variantes de plataforma mantienen las mismas condiciones del usuario?
- [ ] ¿La expansión aporta cobertura real y no introduce términos irrelevantes?
- [ ] ¿Se evitaron cadenas duplicadas o casi idénticas sin justificación?
- [ ] ¿La cadena es lo bastante desarrollada para la complejidad del tema?

## 9. Texto de conclusión para la evaluación

Después de revisar las respuestas del agente, se identifican deficiencias recurrentes en la construcción de cadenas de búsqueda académica. En numerosos casos, las expresiones generadas son demasiado cortas y se limitan a reproducir literalmente las palabras del usuario, sin realizar una identificación, normalización y ampliación suficiente de los conceptos.

También se presentan errores en la estructura booleana: algunas cadenas no incorporan operadores, otras conservan conjunciones del lenguaje natural y varias no agrupan correctamente los sinónimos mediante `OR`. A esto se suma la traducción parcial de los conceptos, pues el agente suele traducir una parte de la consulta y dejar el resto en español, lo que produce estrategias bilingües inconsistentes.

Otro aspecto que requiere atención es la conservación de la intención del usuario. Se observan expresiones innecesarias, términos coloquiales, exclusiones que no se aplican en todas las variantes y preferencias de plataforma o de acceso que no quedan reflejadas correctamente.

Por lo anterior, se recomienda mejorar el proceso de generación para que el agente construya cadenas más completas, pertinentes y reproducibles. Estas deben organizar los conceptos principales en bloques, incorporar sinónimos y equivalencias en ambos idiomas, utilizar correctamente `AND`, `OR`, `NOT` y paréntesis, y respetar las condiciones indicadas por el usuario. La longitud debe aumentar cuando el tema lo permita, pero siempre como resultado de una expansión semántica justificada y no de la adición artificial de palabras.

**El objetivo no es generar cadenas que solamente sean válidas desde el punto de vista sintáctico, sino estrategias de búsqueda académica útiles, completas, coherentes con la intención del usuario y capaces de recuperar literatura relevante.**

---

## 10. Alcance y cautelas

- Las observaciones se basan en las cadenas y respuestas visibles en `respuestas-modal.md`.
- La cantidad de términos reportada por el archivo se conserva como dato del informe; no se recalculó ni se asumió que el número de palabras equivalga a calidad.
- Los ejemplos de mejora son propuestas ilustrativas, no resultados de búsquedas ejecutadas en bases de datos.
- La sintaxis exacta, los campos y los filtros disponibles pueden variar entre plataformas. Las cadenas genéricas deben presentarse como adaptables y no como garantía de compatibilidad universal.
- Los casos de aclaración se distinguen de los fallos de generación para evitar penalizar una decisión razonable del agente.
