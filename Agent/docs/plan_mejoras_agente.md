# Mejora gradual del agente: reglas y aceptación

Estado: etapas 1 a 8 y fase intermedia finalizadas. Fecha: 2026-12-04.

Este documento registra lo acordado con el responsable del producto. Los
informes de cada etapa detallan implementación, pruebas y limitaciones. La etapa 1
registró reglas y línea base sin modificar el servicio. La etapa 2 incorpora
esquema, permisos y migraciones, según su
[informe de implementación y pruebas](../../Backend/docs/rag_etapa_2.md), sin
conectar todavía el nuevo RAG a las consultas.

La etapa 3 incorpora semillas borrador e invalidación selectiva; ver su
[informe y pruebas](../../Backend/docs/rag_etapa_3.md). La etapa 4 incorpora el
módulo administrativo y su API; ver su
[informe y pruebas](../../Backend/docs/rag_etapa_4.md). La etapa 5 incorpora E5
compartido, recuperación de ejemplos vigentes y retirada de FTS5; ver el
[informe, calibración y pruebas](../../Backend/docs/rag_etapa_5.md). La etapa 6 incorpora aclaración temprana y estado por búsqueda; ver su
[informe y comprobaciones](../../Backend/docs/rag_etapa_6.md). La etapa 7 incorpora equivalentes conservadores y planificación de cadenas;
ver su [implementación, pruebas y límites](../../Backend/docs/rag_etapa_7.md).
La etapa 8 cierra la integración, la revisión semántica, las mediciones en CPU
y la limpieza del servicio; ver el [informe final](../../Backend/docs/rag_etapa_8.md).

Antes de la etapa 7 se incorpora una [fase intermedia de entrega](../../Backend/docs/rag_entrega_inicial.md):
publicación del catálogo migrado que supera las reglas existentes, imagen
temporal incluida y corpus inicial autorizado e indexado. Esta autorización
explícita del responsable exceptúa únicamente ese lote de la carga borrador
original de las etapas 2 y 3; las propuestas posteriores siguen requiriendo
los permisos y la revisión habitual. El responsable confirmó conservar en
borrador las 149 revistas con enlaces no disponibles. La etapa 7 incorpora
[planificación conservadora de cadenas](../../Backend/docs/rag_etapa_7.md).

## Reglas de negocio

| ID | Regla acordada |
| --- | --- |
| R01 | El Backend es la autoridad de entidades publicadas, relaciones y capacidades de búsqueda. El agente no consulta Internet para validarlas ni afirma haber encontrado artículos o comprobado resultados. |
| R02 | El RAG contiene ejemplos aprobados por personas con permiso; se admite el lote inicial de entrega autorizado expresamente por el responsable, importado por Sistema con esa procedencia registrada. Orienta interpretación, preguntas y redacción; no acredita relaciones editoriales ni amplía la oferta del catálogo. Las conversaciones no lo alimentan automáticamente. |
| R03 | Multilingual-e5-small será el modelo de similitud multilingüe previsto. Su puntuación ordena candidatos: no prueba equivalencia, pertinencia editorial ni representa una probabilidad de acierto. Los umbrales se calibrarán con ejemplos positivos y negativos; no se fija un valor arbitrario en esta etapa. |
| R04 | El generador puede proponer equivalentes en el idioma del usuario, vinculados al término original y sometidos a validación conservadora. Se aceptó usar variantes seguras y un vocabulario explícito revisable, separado del RAG: sin respaldo en ese vocabulario se conserva el original. E5 no acredita equivalencia. Se preservan objeto, propósito, método, población, contexto y negaciones. Una técnica, especie, material o finalidad relacionados no se vuelven sinónimos. Ante duda se conserva el original sin pedir al usuario que elija sinónimos. |
| R05 | Las cadenas mantienen el idioma del usuario. Se permite traducir al idioma del usuario los títulos de revistas indexadas pertinentes, usando relaciones válidas del Backend. Los títulos no crean relaciones nuevas ni autorizan incorporar todo su vocabulario a la consulta. No se añaden variantes en inglés por defecto. |
| R06 | Si falta información que cambia materialmente la búsqueda, se pregunta pronto, antes de la expansión y selección costosas. Máximo dos rondas de aclaración por búsqueda, conservando lo ya conocido y sin repetir preguntas. Brevedad no equivale a ambigüedad: una consulta clara no necesita especie, sustrato u otros detalles adicionales obligatorios. |
| R07 | Tras dos rondas, o si el usuario no quiere precisar, se ofrecen las interpretaciones plausibles que realmente permite el contexto, explicando sus supuestos. Máximo tres cadenas por plataforma en total, incluyendo interpretaciones y variantes. Se permiten menos de tres; nunca se rellenan opciones con temas inventados. |
| R08 | La cobertura débil o ausente no obliga a pedir aclaraciones si el tema es claro. Se ofrece una cadena temática general sólida con equivalentes seguros, OR y paréntesis para alternativas y AND entre conceptos. Se indica el límite de cobertura sin atribuir respaldo editorial. No basta repetir literalmente el prompt. Una negación no se transforma ciegamente en NOT. |
| R09 | Las cadenas de una plataforma respetan únicamente la sintaxis y filtros declarados por el Backend. Si no soporta agrupación, se generan alternativas simples dentro del límite total. Una cadena general usa convenciones booleanas básicas sin garantizar compatibilidad universal. |
| R10 | La administración tendrá un módulo propio en el Frontend y permisos separados para proponer y aprobar. Se admiten ejemplos de aclaración, abstención y no expansión. No se exige que sean personas diferentes, salvo que se acuerde posteriormente. |
| R11 | El ciclo contempla borrador, aprobado, suspendido/pendiente de revisión y retirado. Se conserva autoría, aprobación, fechas y versiones. Modificar un aprobado requiere nueva revisión; la versión anterior puede seguir vigente solo si conserva validez. Solo se recuperan versiones aprobadas, activas, con dependencias válidas y embedding actualizado. |
| R12 | Cada ejemplo declara sus dependencias. Un cambio relevante de entidad o relación suspende únicamente los ejemplos afectados, conservando contenido e historial. Una persona autorizada corrige, confirma o retira; no se reescriben ni eliminan automáticamente. La comprobación final usa el catálogo vigente y operaciones locales o agrupadas, sin una llamada al Backend por cada ejemplo. |
| R13 | Las semillas nuevas se crean como borradores a partir de relaciones existentes. Excepción autorizada: el corpus versionado de entrega se importa aprobado, únicamente con dependencias publicadas y válidas. Publicar cualquier otra revista no aprueba ejemplos automáticamente. Los ejemplos generales sin dependencias editoriales pueden aprobarse sin esperar publicaciones. |
| R14 | Las semillas usan claves estables y carga idempotente: no duplican, sobrescriben ediciones humanas ni reactivan retirados o suspendidos. Esquema, semillas y cálculo de embeddings son pasos separados. Una migración de base existente conserva estados, aprobaciones, dependencias y vectores; una carga nueva resuelve dependencias por claves estables, sin suponer IDs numéricos iguales. Las dependencias ausentes quedan pendientes de revisión. |
| R15 | Se prevé PostgreSQL con la extensión pgvector instalada, habilitada y soportada por el proveedor; no basta una versión de PostgreSQL. Los embeddings registran modelo/revisión y huella del texto. El componente E5 se comparte, sin cargar una copia por trabajador. Si la recuperación falla o no aporta ejemplos pertinentes, el agente continúa sin RAG cuando la intención esté suficientemente clara. |
| R16 | Se recuperan como máximo tres ejemplos pertinentes, no duplicados y apropiados para la fase del diálogo. La selección no revisa todos los registros contra el Backend por solicitud. El contexto y el contador de aclaraciones pertenecen a cada búsqueda de cada chat; no se comparten entre usuarios. Una consulta nueva reinicia su ciclo. |

## Línea base encontrada en el código

| Parte | Comportamiento actual | Diferencia respecto al objetivo |
| --- | --- | --- |
| [Runtime](../src/biblioteca_agent/runtime.py) | Recupera un ejemplo léxico, clasifica, verifica aspectos, selecciona programas y plataformas del catálogo y construye cadenas. | No hay recuperación vectorial ni planificación explícita de equivalentes validados. |
| RAG original (retirado en la etapa 5) | SQLite FTS5 con ejemplos del archivo local. | Sustituido por [recuperación supervisada](../../Backend/apps/agent/rag_retrieval.py), administración y control de vigencia. |
| [Estado del diálogo](../src/biblioteca_agent/contracts.py) y [seguimientos](../src/biblioteca_agent/dialogue.py) | Conservan tema, destinatarios, exclusiones y filtros estructurados. | No existe contador de dos rondas ni estado explícito de interpretaciones pendientes. |
| [Constructor](../src/biblioteca_agent/search.py) | Conserva términos de origen; usa AND y algunas alternativas literales con OR. Respeta capacidades declaradas. | No agrupa equivalentes semánticos nuevos ni planifica varias cadenas simples como alternativa a agrupación. |
| Respuesta de cobertura insuficiente en [runtime](../src/biblioteca_agent/runtime.py) | Devuelve una cadena genérica con el tema normalizado. | La alternativa general todavía puede ser una repetición del tema, sin expansión segura. |
| [Contrato público](../src/biblioteca_agent/contracts.py) | Valida estados, programas y búsquedas; cada búsqueda tiene plataforma, cadena y justificación. | Debe decidirse en su etapa si supuestos y procedencia semántica requieren campos nuevos o datos internos. No se modifica ahora. |

La tabla describe la línea base de la etapa 1, no el estado posterior a las
entregas. Los avances y las brechas que permanecen se registran en el informe
de cada etapa. Las pruebas con clasificación controlada verifican reglas y
flujo, no la calidad de interpretación de un modelo generativo real.

## Casos de aceptación

El corpus [acceptance_business_cases.json](../tests/evaluation/acceptance_business_cases.json)
incluye consultas claras, ambigüedad, seguimiento, cobertura débil, límites
semánticos, administración y despliegue. Cada caso identifica las reglas y
observaciones necesarias, sin imponer una respuesta textual exacta.

Es una especificación de aceptación, no un conjunto de ejemplos aprobados
ni una batería ejecutable por el evaluador actual. No cargarla en el
RAG ni pasarla a `evaluation/run.py`, cuyo formato y propósito son diferentes.
Los escenarios de catálogo utilizan condiciones explícitas: no afirman que la
plataforma publicada tenga hoy una cobertura concreta. Los IDs de entidades se
resolverán en fixtures controladas, sin inventar IDs de producción.

La validación semántica deberá verificar equivalentes por concepto y preservar
restricciones. No bastará contar AND/OR, medir similitud o comparar cadenas
exactas. Los criterios negativos (no ampliar tema, no inventar relaciones, no
filtrar información de otro chat) son condiciones obligatorias.

## Etapas y condiciones de cierre

| Etapa | Entrega acotada | Verificación antes de continuar |
| --- | --- | --- |
| 1 | Reglas, corpus de aceptación y línea base del código existente. | Regresiones actuales ejecutadas; resultados y brechas documentados, sin atribuir aprobación a funciones aún ausentes. |
| 2 | Modelo de datos, extensión vectorial, permisos y migraciones. | Migración limpia y sobre base existente; permisos separados y restricciones de aprobación. |
| 3 | Semillas borrador, dependencias e invalidación selectiva. | Repetición de carga sin duplicados ni pérdida de trabajo humano; cambios suspenden solo afectados. |
| 4 | Módulo administrativo del Frontend y API de revisión del Backend. | Proponer, revisar, aprobar, suspender y retirar con permisos y trazabilidad. |
| 5 | E5 y recuperación de ejemplos elegibles. | Ranking multilingüe, aislamiento de inactivos, vigencia de embeddings, hasta tres ejemplos y continuidad sin RAG. |
| 6 | Aclaración temprana y estado por búsqueda. | Dos rondas máximas, reinicio por tema nuevo, seguimiento e independencia entre chats. |
| 7 | Equivalentes conservadores y planificación de cadenas. | Validación de alcance, idioma, negaciones, sintaxis, cobertura general y límite de tres cadenas. |
| 8 | Integración completa y revisión final. | Casos funcionales completos, revisión semántica de respuestas reales y medición de tiempo/memoria en CPU. |

La etapa 5 retiró el almacén FTS5, indexador, configuración, recursos y pruebas
exclusivas del recuperador anterior. El arranque de la API nueva elimina sus
índices reconstruibles en ubicaciones conocidas, preservando modelos y snapshots.
La retirada no incluye SQLite como motor de pruebas de reglas del Backend.

Cada etapa termina informando cambios, pruebas, fallos y limitaciones. Un fallo
material de lo implementado se corrige antes de avanzar; una función futura se
mantiene explícitamente pendiente. Las decisiones nuevas que alteren dominio,
reglas o pérdidas admisibles se consultan antes de implementarlas.

## Ejecución de la línea base

Se monta el código actual sobre la imagen API existente y se ejecuta unittest
con `--network none`, sin arrancar inferencia ni descargar modelos. El informe
de la ejecución está en [linea_base_etapa_1.md](linea_base_etapa_1.md).

```bash
docker run --rm --network none -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$PWD/Agent/tests:/app/tests:ro" \
  -v "$PWD/Agent/src:/app/src:ro" \
  -v "$PWD/Agent/scripts:/app/scripts:ro" \
  -v "$PWD/Agent/resources:/app/resources:ro" \
  biblioteca-agent-api:latest python -m unittest discover -s tests -v
```
