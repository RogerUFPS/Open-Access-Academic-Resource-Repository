# Etapa 8: integración, revisión semántica y limpieza final

Estado: finalizada. Fecha local: 2026-12-04.

## Alcance

El cierre conserva las reglas R01–R16 del [plan](../../Agent/docs/plan_mejoras_agente.md).
No añade fuentes editoriales ni acceso del agente a Internet. Mantiene las
149 revistas con enlaces no disponibles como borrador, las 1.498 publicadas
y el corpus inicial de 71 ejemplos autorizado para la entrega.

## Limpieza

- Un único [pyproject.toml](../../Agent/pyproject.toml) sustituye los dos archivos
  de requisitos. Las versiones directas se conservan. Las dependencias comunes
  se declaran una vez y los extras `api` y `embeddings` mantienen instalaciones
  independientes. PyTorch se obtiene del índice CPU antes de instalar el extra
  del encoder, evitando descargar CUDA.
- El [Dockerfile](../../Agent/Dockerfile) copia únicamente el código del servicio
  correspondiente. La API no necesita PyTorch ni Sentence Transformers. Las
  pruebas del encoder con dobles reciben su código mediante un montaje de prueba
  en el [Compose principal](../../docker-compose.yml), sin cargar sus pesos.
  El target `api` precede a `embeddings` para evitar instalar PyTorch al
  construir la API con el constructor clásico. La etapa final conserva la API
  como resultado predeterminado de `docker build`; se comprobó que tiene las
  mismas capas de ejecución que el target probado.
- Se retiran cuatro documentos locales obsoletos: la guía del adaptador Modal,
  su comparación de endpoints, el JSON de mediciones GPU y la revisión antigua
  de variables que todavía recomendaba vLLM, FTS5 y el perfil `local-agent`.
  No describían el despliegue actual y no tenían consumidores activos.
- Se retiran los dos generadores de informes exclusivos de las comparaciones
  antiguas 8B/Q4/Q8 y 3B, que ya no corresponden a los tres modelos soportados.
  Los evaluadores vigentes exigen un snapshot explícito, en lugar de apuntar
  por defecto a un archivo de una evaluación antigua ausente de la entrega.
- Se conservan los tres perfiles vigentes, las herramientas utilizadas por el
  runtime, fixtures, evaluadores vigentes y evidencia de las etapas. El pequeño
  [limpiador de índices antiguos](../../Agent/src/biblioteca_agent/legacy_cleanup.py)
  sigue siendo necesario para actualizar instalaciones anteriores: solo retira
  los archivos FTS5 conocidos, sin borrar modelos ni snapshots.
- No se modifican archivos privados de configuración ni se eliminan volúmenes
  persistentes o datos de usuarios.

## Verificación reproducible

El nuevo [arnés de integración](../../Agent/tests/evaluation/final_integration.py)
utiliza las vistas DRF, crea conversaciones en la base temporal, acepta turnos,
ejecuta `process_turn`, llama al cliente real del Backend y comprueba el estado
persistido. La publicación en RabbitMQ se desactiva exclusivamente en el arnés;
el trabajador se invoca directamente. No se reemplazan el cliente HTTP, el
recuperador, el generador ni sus respuestas.

Cada payload se guarda antes de validar el contrato o ejecutar aserciones.
Los filtros reciben el estado que el Backend guardó del turno anterior: no se
reconstruye un UUID para simular continuidad. Se comprueban también el límite
de tres cadenas por plataforma, las capacidades del catálogo, las dos rondas
de aclaración y la separación de los historiales mediante sus tokens.

Las pruebas usan una red Docker interna, PostgreSQL desechable y los pesos ya
almacenados. No cambian la base persistente del sistema ni envían correos.
El comando y las precauciones están en el [README del agente](../../Agent/README.md).

## Cobertura de aceptación

| Casos | Evidencia automatizada principal |
| --- | --- |
| A01, A04–A06, A08 | Planificación y flujo: conservación de objeto y proceso, negaciones, equivalentes revisados, cobertura parcial/general y sintaxis por plataforma. |
| A02, A03, A09, A20 | Aclaraciones: máximo de dos rondas, rechazo a precisar, respuesta incierta, reinicio de tema y presupuesto por búsqueda. |
| A07 | Cadenas en el idioma del usuario y rechazo de vocabulario ajeno; traducir títulos está permitido, pero no se implementó un traductor automático. |
| A10 | Estado concurrente por solicitud y control de acceso a conversaciones en el Backend. |
| A11 | Ejemplos RAG acotados, sin copiar relaciones ni forzar clasificación o conocimiento editorial. |
| A12–A15, A19 | Permisos separados, versiones, aprobación, invalidación selectiva, publicación y preservación de ediciones humanas al reiniciar. |
| A16 | PostgreSQL local con pgvector, migración limpia y conservación de registros; no se atribuye una prueba sobre un proveedor cloud concreto. |
| A17, A18 | Elegibilidad de vectores, calibración multilingüe, consultas agrupadas con 100/1.000 ejemplos y continuidad sin recuperador. |

Estas comprobaciones incluyen respuestas controladas para aislar reglas de
negocio. No se presentan como veinte evaluaciones del generador real. Las
conversaciones reales y sus límites se detallan por separado al terminar.

## Verificaciones automatizadas completadas

- Agente: 221 pruebas aprobadas sobre el código actual en 163,897 s; repetición
  con la imagen final y el perfil oficial `agent-tests` del Compose: 221
  aprobadas en 160,140 s. Esta segunda ejecución monta únicamente las pruebas
  y el código del encoder utilizado por sus dobles; el runtime de la API procede
  de la imagen, sin montar todo su código fuente.
- Tras corregir el inventario: 51 regresiones enfocadas aprobadas en 125,593 s;
  suite completa de la imagen de entrega, **223 pruebas aprobadas en 142,983 s**.
- Backend: 448 pruebas aprobadas sobre PostgreSQL real en 610,823 s. Incluyen
  chat, serialización, catálogo, permisos, revisiones y dependencias del RAG,
  publicación inicial, almacenamiento y preservación de las semillas.
- Prueba ampliada de escala: aprobada en 36,088 s, con 100 y 1.000 ejemplos
  elegibles creados por los servicios de propuesta/aprobación. En esta fixture
  de guías generales mantiene el mismo número de consultas que con un ejemplo,
  con máximo de cinco, y devuelve hasta tres. Las dependencias editoriales se
  resuelven agrupadas por tipo de relación. Esto no garantiza cinco consultas
  para cualquier combinación de dependencias ni un tiempo constante del escaneo.
- Encoder reconstruido: repite exactamente el umbral `0.879637`, el margen
  `0.006665` y los resultados de la calibración de etapa 5. En validación obtiene
  12 positivos correctos, cero falsos positivos y cero omisiones; en el conjunto
  reservado, nueve correctos, cero falsos positivos y tres omisiones. No se
  confunde esta precisión sobre fixtures con una garantía sobre cualquier tema.
- `pip check` sin conflictos en ambos servicios. En la API final se comprobó
  que no están instalados PyTorch ni el módulo del encoder; el manifiesto
  `biblioteca-agent-runtime` está instalado correctamente.
- El Compose valida con `config --quiet`, sin mostrar configuración privada.
  Los targets `api` y `embeddings` se reconstruyen correctamente. Los comandos
  de evaluación vigentes conservan `--help` funcional y exigen catálogo explícito.
- No faltan migraciones (`makemigrations --check --dry-run`). Se comprobó la
  coincidencia de las claves Backend/API, Backend/encoder y API/inferencia
  resolviendo la configuración en memoria y mostrando solo resultados booleanos.
- Frontend: los archivos de comprobación `agent-chat.test.mjs` y
  `agent-mutations.test.mjs` terminan correctamente con `node --test`. Se revisó
  además el seguimiento de turnos de [AgentPanel](../../Frontend/src/features/public/agent/AgentPanel.jsx):
  mientras el turno siga en cola/ejecución, conserva su ID y consulta con espera
  progresiva; puede reanudarlo desde la sesión guardada. No hay un límite corto
  de intentos que cancele una inferencia lenta. No se cambia la interfaz ni se
  presenta esta comprobación como una navegación completa del navegador.

## Conversación real: bioplásticos y continuidad

Se ejecutó la consulta original a través de las vistas del chat y del trabajador
real, sin sustituir el cliente o la inferencia. El primer turno completó en
1.704,857 s (28 min 25 s), con dos inferencias: intención, 718,147 s; interpretación
disciplinar, 981,111 s. No pidió aclaración adicional. Seleccionó Ingeniería
Biotecnológica y DOAJ, con 195 revistas como cobertura **disciplinar**, dejando
explícito que esto no confirma artículos sobre el tema.

Revisión semántica de la respuesta inicial:

- Conserva el propósito de producción, el objeto bioplásticos y el proceso de
  fermentación microbiana. El programa sigue siendo destinatario, no parte del tema.
- Las tres cadenas combinan esos conceptos con AND. Las variantes opcionales
  cambian plural/singular y fermentación microbiana/por microorganismos.
- No incorpora biodegradación, una especie, sustrato o técnica más específica.
  No introduce vocabulario de títulos ajenos ni atribuye respaldo al ejemplo RAG.
- No utiliza paréntesis ni campos inventados para DOAJ, porque el catálogo no
  declara agrupación. La ausencia de OR en esas cadenas es correcta.

Los seguimientos reales «Solo en español» y «Solo en inglés» completaron en
4,694 s y 4,366 s, respectivamente, sin inferencias nuevas y con verificación
reutilizada. Conservan exactamente el tema y el identificador de búsqueda del
primer turno persistido. Las cadenas temáticas permanecen en español: únicamente
cambia la plantilla registrada `index.language:es`/`index.language:en`.
La cobertura filtrada queda en 42/179 revistas, respectivamente.

Esta vez no se reconstruyó ningún estado para continuar: la conversación inicial
y ambos seguimientos usan el estado realmente guardado por el Backend. Queda
resuelta la limitación de continuidad documentada en la etapa 7.

El primer turno recuperó un ejemplo aprobado cercano al caso, con similitud E5
0,983883; los seguimientos no recuperaron ejemplos. Es una prueba funcional de
regresión con el corpus entregado, **no** una prueba ciega de generalización ni
una estimación de exactitud del modelo en temas nuevos. La similitud tampoco
se presenta como probabilidad de pertinencia editorial.

## Fallo encontrado durante la integración y corrección

La primera ejecución se detuvo en «¿Cuántos programas académicos hay en el
catálogo?»: después de 215,806 s, la ruta de inventario pedía una plataforma,
aunque la pregunta solicitaba el total de programas. El payload y el estado
quedaron guardados antes de la aserción; no se perdió la evidencia anterior.

Se corrigió el reconocimiento de esa pregunta global explícita. Ahora utiliza
el número de programas del snapshot obtenido por la herramienta del Backend,
sin pedir al generador un dato que ya existe. El reconocimiento es completo y
acotado: no acepta silenciosamente sufijos como «en español», «en DOAJ» o
«relacionados con medicina» para devolver un total global que ignore condiciones.
No modifica la interpretación o planificación de las búsquedas bibliográficas.
Se añadieron regresiones del total y de la conservación de condiciones.

La repetición real sobre la imagen corregida devuelve **52 programas en 1,526 s**,
estado `informacion_catalogo` y cero inferencias. El dato se contrasta con el
snapshot; no procede del texto del modelo.

El arnés admite `--skip-search` para repetir catálogo y aclaraciones sin volver
a generar una búsqueda ya verificada y guardada. Su registro distingue esa
repetición parcial. La evidencia de las tres respuestas de búsqueda procede de
la imagen anterior a esta corrección puntual del inventario; su ruta temática
permanece idéntica y se vuelve a comprobar con las regresiones automatizadas.

## Aclaración real y cierre del ciclo

La conversación «Quiero investigar modelos» → «Modelos para analizar sistemas»
→ «Todavía no tengo claro el tipo de sistema» conserva su propio identificador,
sin programas ni filtros heredados del chat de bioplásticos.

La primera respuesta pregunta qué tipo de modelos y con qué propósito, antes
de verificar disciplinas o construir cadenas. En el segundo turno el generador
propone una pregunta repetida: la guarda la bloquea y cierra el ciclo tras una
ronda, con `modelos AND analizar sistemas` como orientación general. No fuerza
una segunda pregunta para rellenar el presupuesto. La respuesta incierta final
conserva tema y estado cerrado, sin inferencia ni nueva pregunta.

Esto reproduce la regla y la limitación ya documentadas en la
[etapa 6](rag_etapa_6.md): dos rondas son un máximo, no una obligación. Las
pruebas controladas verifican también el agotamiento de dos rondas y la
posibilidad de una segunda pregunta distinta tras una respuesta parcial. La
conversación real de esta entrega **no** demuestra dos preguntas generadas
consecutivamente; demuestra el cierre seguro ante repetición.

Revisión semántica: la cadena final sigue siendo amplia porque el usuario no
precisó el sistema. No se incorpora una especialidad matemática, informática o
clínica por suposición; las interpretaciones anteriores que no conservan todo
el contexto no se convierten en consultas. Se mantienen AND y los conceptos
conocidos, sin inventar sinónimos para introducir OR ni afirmar una plataforma
que los respalde. La curiosidad del generador conserva esta limitación: puede
proponer una pregunta repetida y activar el cierre conservador.

El corpus no cambió durante la repetición: 71 ejemplos, 71 revisiones,
71 embeddings y 142 eventos de revisión antes y después. Ninguna conversación
se transformó en un ejemplo ni modificó aprobaciones.

## Tiempos y recursos observados

| Turno correcto | Tiempo completo del turno | Inferencias |
| --- | ---: | ---: |
| Bioplásticos, consulta inicial | 1.704,857 s | 2 |
| Filtro de publicaciones en español | 4,694 s | 0 |
| Filtro de publicaciones en inglés | 4,366 s | 0 |
| Inventario global de programas, corregido | 1,526 s | 0 |
| Solicitud ambigua inicial | 264,983 s | 1 |
| Respuesta parcial; bloqueo de pregunta repetida | 290,825 s | 1 |
| Desconocimiento tras cerrar el ciclo | 1,472 s | 0 |

Además se ejecutó el inventario fallido previo a la corrección, explicado arriba.
No se calcula un promedio mezclando búsquedas, preguntas y filtros.

Host: AMD FX-8320, ocho hilos detectados y aproximadamente 16 GiB de RAM.
Qwen3-4B-Instruct-2507 Q4_K_M en llama.cpp `918fe468d`, contexto 8.192,
un slot, ocho hilos de generación detectados automáticamente, cuatro de
prefill, batch 512 y ubatch 128, cero capas GPU. Se conservaron los límites
configurados: 768 tokens de intención y 1.024 de verificación; el primer caso
produjo 140 y 198 tokens, respectivamente.

Se tomaron 186 muestras entre 00:09:44 y 01:02:55 UTC del 5 de diciembre
(19:09:44–20:02:55 del 4 de diciembre en Colombia), aproximadamente cada
15–20 segundos. La ventana incluye inferencias, pausas, regresiones y la
reconstrucción puntual; son mediciones funcionales, no un benchmark aislado.

| Componente | Memoria máxima observada | CPU máxima muestreada |
| --- | ---: | ---: |
| Proceso Qwen con pesos, RSS | 4,194 GiB | llama.cpp: 764,52 % |
| Servicio E5, memoria de contenedor | 786,90 MiB | 54,54 % |
| API, memoria de contenedor | 77,69 MiB | 142,75 % |
| Contenedor Backend de validación | 134,90 MiB | 72,48 % |

Un 100 % de CPU corresponde aproximadamente a un núcleo. El máximo observado
fue un único proceso con pesos residentes; el supervisor no carga otro modelo.
La memoria de contenedor de Docker descuenta ciertas páginas de caché y no es
la misma métrica que RSS: estas cifras no se suman como un pico total del sistema.
El muestreo puede omitir picos breves. El host mantuvo al menos 4,816 GiB de RAM
disponible en las muestras; la swap usada pasó de 1,895 a 2,626 GiB durante la
ventana completa, que también incluye otras tareas del host.

## Conclusión y alcance del cierre

Las respuestas revisadas conservan el objeto, proceso e idioma, aplican los
filtros sobre relaciones vigentes y distinguen orientación general de cobertura
disciplinar. Los seguimientos mantienen el contexto real guardado por chat; los
tokens de otro chat no permiten acceder a su historial. El cierre ante
ambigüedad protege el alcance en lugar de inventar una aplicación.

La expansión sigue limitada al vocabulario revisado y el generador puede
repetir preguntas; el RAG no añade conocimiento editorial ni modifica pesos.
El tiempo de inferencia sigue siendo la principal limitación operativa. La
prueba real se ejecutó secuencialmente con Qwen, no compara la calidad de los
tres perfiles ni estima capacidad con múltiples consultas simultáneas. Tampoco
comprueba artículos en Internet, un proveedor cloud, navegación visual o entrega
por RabbitMQ; estos límites no se presentan como funciones verificadas aquí.

Se cierra el plan de ocho etapas con la corrección del inventario aprobada por
las regresiones y la repetición real. Las bases y contenedores de validación son
temporales; los datos persistentes del sistema y sus archivos privados se conservan.
