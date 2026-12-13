# RAG supervisado: E5 y recuperación vectorial

Etapa 5 del [plan](../../Agent/docs/plan_mejoras_agente.md). Sustituye la
recuperación local por PostgreSQL/pgvector y un codificador CPU compartido.
No implementa las dos rondas de aclaración ni la planificación de equivalentes
previstas para las etapas 6 y 7.

## Recorrido de una consulta

1. El Backend sincroniza el snapshot del catálogo con el agente.
2. Antes de pedir inferencia, busca embeddings elegibles de las tres fases.
   Si no existen, continúa sin llamar al codificador.
3. `agent-embeddings` representa una sola vez el mensaje actual con E5. No recibe cookies,
   IP ni credenciales del visitante; solo la clave del servicio privado.
4. PostgreSQL ordena vecinos por distancia coseno. La búsqueda es exacta:
   no necesita entrenar ni reconstruir un índice aproximado para este volumen.
5. El Backend comprueba dependencias por lotes, descarta duplicados y aplica
   el umbral absoluto y la cercanía al mejor vecino válido dentro de cada fase.
   Devuelve hasta tres ejemplos completos y 4000 caracteres por fase.
6. El agente recibe las guías junto a la solicitud autenticada. Las referencias
   a ejemplo, versión, puntuación y fase de los ejemplos usados quedan en el
   análisis administrativo. No se
   conservan como estado de otra conversación ni se vuelven fuentes editoriales.

Los ejemplos de `clarification` guían la interpretación inicial. En
`recommendation`, si hay dos agrupaciones distintas construidas a partir del
tema, los ejemplos orientan la elección entre ellas. `abstention` orienta si
conviene ofrecer una redirección a una búsqueda académica después de que el
agente determine que la petición está fuera de alcance. Estas dos decisiones
son opcionales y conservan la respuesta base si no hay ejemplos, si no se puede
elegir una opción válida o si falla la inferencia auxiliar. Los ejemplos no
deciden cobertura editorial, permisos, filtros ni sintaxis de plataforma.
El RAG no es todavía un buscador semántico del catálogo ni un diccionario de
sinónimos: solo recupera ejemplos humanos del comportamiento esperado.

Si se actualizan los servicios por separado, despliega `agent-api` antes que
los workers de Django: la versión nueva acepta las solicitudes anteriores y el
contrato ampliado de hasta nueve ejemplos.

Implementación: [rag_retrieval.py](../apps/agent/rag_retrieval.py),
[cliente del agente](../apps/agent/client.py),
[contrato privado](../../Agent/src/biblioteca_agent/contracts.py) y
[runtime](../../Agent/src/biblioteca_agent/runtime.py).

## Codificador único

El target `embeddings` del [Dockerfile del agente](../../Agent/Dockerfile)
construye `agent-embeddings`, definido en el [Compose principal](../../docker-compose.yml).
Usa Sentence Transformers 5.1.2 y PyTorch 2.8.0 CPU, en un único proceso Uvicorn.
Los procesos web/Celery y el agente generativo no importan esas dependencias ni
cargan otra copia de E5. No se descarga otro modelo generativo ni se altera su
selección o el flujo de sustitución de pesos.

El perfil fija `intfloat/multilingual-e5-small` en la revisión
`614241f622f53c4eeff9890bdc4f31cfecc418b3`, con 384 componentes normalizados.
Los prefijos `query: ` y `passage: ` se aplican también a idiomas distintos del
inglés, según la [ficha oficial de E5](https://huggingface.co/intfloat/multilingual-e5-small).
El algoritmo de representación `passage-message-context-v1` forma parte del
identificador del perfil. Cambiarlo exige recalcular embeddings y recalibrar.

Para los documentos se representa mensaje y contexto, sin hacer que la respuesta
esperada domine el ranking. La huella sigue vinculada a todo el contenido de la
revisión: cambiar la guía o la respuesta también requiere un nuevo embedding.
Se rechazan textos que excedan 512 tokens, en vez de truncar silenciosamente
restricciones o negaciones. Un ejemplo completo que no quepa en el presupuesto
del contexto tampoco se recorta: no participa en esa recuperación.

La primera preparación descarga pesos públicos al volumen
`agent-embeddings-cache`; las consultas no se guardan en él. Las siguientes
consultas reutilizan el modelo cargado. Tras la primera descarga se carga la
ruta local de la revisión completa, evitando llamadas de metadatos de Transformers
al reiniciar sin red. Una única admisión de cálculo evita
colas ilimitadas; cuando está ocupado devuelve 429 y el Backend continúa sin RAG.
`/health` distingue liveness de `ready`, para que la descarga inicial o una caída
del codificador no impida arrancar el resto del conjunto.

## Indexación después de la aprobación

La aprobación conserva su significado humano. Después del commit solicita la
indexación en la cola existente `harvesting`, separada de inferencia y control
de modelos. No carga E5 dentro de ese trabajador. Un fallo del broker o del
codificador no deshace la aprobación: deja su embedding pendiente.

Beat inicia una reconciliación cada dos minutos, por lotes de 32 revisiones y
continuaciones con cursor. Las revisiones fallidas de un lote no bloquean los
lotes siguientes. La indexación es idempotente para revisión/modelo/receta,
comprueba dependencias antes de calcular y vuelve a comprobar estado y versión
activa antes de guardar. Nunca aprueba ni reactiva por calcular un vector.

```bash
docker compose exec backend python manage.py index_rag_examples --limit 100
```

Este comando prepara las aprobaciones pendientes; no publica revistas, no
aprueba semillas ni sobrescribe decisiones humanas. Si un texto excede el límite
o el servicio falla, identifica la revisión pendiente y termina con error.
El panel informa si el índice de la versión vigente está preparado o pendiente.
Un vector histórico se conserva, pero no se recupera por existir en la tabla.

## Elegibilidad y continuidad

Una revisión participa únicamente si coinciden:

- Ejemplo aprobado y revisión activa, con aprobación humana registrada.
- Modelo, revisión de pesos y receta de representación esperados.
- Huella del embedding, huella registrada y contenido actual de la revisión.
- Dependencias existentes, publicadas y con sus huellas vigentes.
- Fase apropiada, relevancia suficiente y presupuesto de contexto.

Se consultan hasta 32 candidatos y se comprueban sus dependencias agrupadas por
modelo; no se consulta el Backend por HTTP para cada ejemplo. El ranking no
certifica equivalencia conceptual ni cobertura editorial. Los prompts del
clasificador y las validaciones deterministas mantienen separados mensaje actual,
ejemplos y relaciones del catálogo.

Una revisión antigua, propuesta pendiente, ejemplo suspendido/retirado, modelo
antiguo o embedding obsoleto queda excluido. Una propuesta nueva no desplaza la
aprobación vigente; al aprobarla, esa versión nueva espera su propio embedding.
Si el codificador falla, no responde dentro del plazo, está ocupado o no hay
vecinos suficientes, el agente continúa con el mensaje y catálogo actuales.
No se reutiliza el resultado de otra solicitud como alternativa.

## Calibración

El [corpus de aceptación](../apps/agent/tests/fixtures/rag_retrieval_cases.json)
contiene 12 ejemplos sintéticos y 72 consultas de aclaración, recomendación y
abstención en español, inglés y portugués. Nunca se carga como semilla ni como
aprobaciones de producción. El [comando de calibración](../apps/agent/management/commands/calibrate_rag.py)
no modifica la base ni la configuración:

```bash
docker compose exec backend python manage.py calibrate_rag --output /tmp/rag-calibration.json
```

El primer criterio, basado solo en un mínimo absoluto, recuperó el ejemplo
correcto en las 12 consultas positivas de validación pero agregó siete vecinos
incorrectos. Esa validación se utilizó como diagnóstico, no como una prueba
final independiente. Se añadió un límite de diferencia respecto al mejor vecino.
Ambos valores se calculan con el conjunto de calibración: máximo de negativos
más 0,0005 y menor separación de un vecino incorrecto menos 0,0005.

Valores del perfil: similitud mínima **0,879637** y separación máxima del mejor
vecino **0,006665**. No representan porcentajes de confianza. No se rellena el
máximo de tres cuando los vecinos restantes no cumplen ambos límites.

| Conjunto | Casos positivos / negativos | Recuperados correctos | Incorrectos recuperados |
| --- | --- | --- | --- |
| Calibración ES/EN | 24 / 9 | 20 de 24 | 0 |
| Validación PT y negativos adicionales, utilizada durante el diagnóstico | 12 / 6 | 12 de 12 | 0 con el criterio final |
| Grupo adicional separado, no usado para calcular los parámetros | 12 / 9 | 9 de 12 | 0 |

Los siete casos positivos sin recuperación continúan sin RAG. El
[informe reproducible](rag_calibration_stage5.json) incluye perfil, huella del
corpus, puntuaciones y conjuntos. Es una evaluación pequeña de recuperación,
no una garantía de pertinencia para todo el catálogo ni una medición de calidad
de respuestas generativas. Al ampliar los ejemplos aprobados deben incorporarse
casos representativos a la evaluación y revisar estos límites.

## Configuración y despliegue

Los parámetros se declaran en los `.env` de sus carpetas, sin introducir
`environment` en Compose. [Agent/.env.example](../../Agent/.env.example) añade
`RAG_ENCODER_THREADS=2`; [Backend/.env.example](../.env.example) incorpora:

```dotenv
RAG_ENABLED=true
RAG_ENCODER_URL=http://agent-embeddings:8000
RAG_QUERY_TIMEOUT_SECONDS=3
RAG_INDEX_TIMEOUT_SECONDS=60
RAG_MIN_SIMILARITY=0.879637
RAG_MAX_SIMILARITY_GAP=0.006665
```

La clave `AGENT_SERVICE_API_KEY` del Backend debe coincidir con `AGENT_API_KEY`
del agente y del codificador. El codificador no publica puertos al host.
Para aplicar las imágenes y tareas nuevas:

```bash
docker compose up -d --build
```

No hay otra migración de esquema en esta etapa. Se requieren las migraciones de
las etapas 2 y 3 y PostgreSQL con pgvector instalado/habilitado. Las semillas
permanecen borradores: un despliegue nuevo no comienza con aprobaciones
inventadas. La restauración de una base conserva versiones y vectores; si no
coincide el perfil de representación, se regeneran sin reaprobar su contenido.

## Retirada de FTS5

Se retiraron el almacén/indexador local, la herramienta RAG antigua no utilizada,
`AUTO_INDEX_RAG`, `RAG_DB_PATH`, el lote local de doce ejemplos y sus pruebas
exclusivas. Esos archivos no se convierten en aprobaciones de la administración.
Las regresiones del flujo usan solicitudes con/sin ejemplos suministrados por el
Backend, sin depender de un índice local para simular el clasificador.

Al arrancar la API nueva, [legacy_cleanup.py](../../Agent/src/biblioteca_agent/legacy_cleanup.py)
retira exclusivamente `rag.sqlite3`, `rag.sqlite3-wal` y `rag.sqlite3-shm` de las
dos ubicaciones conocidas del servicio (`/app/data` y `/tmp/biblioteca`). No borra
el volumen compartido, la selección de modelo ni snapshots del catálogo. No
persigue rutas personalizadas externas: si se configuró otra ubicación, su
índice reconstruible debe retirarse al desplegar la API nueva. SQLite sigue
siendo un motor válido para pruebas del Backend; no es el recuperador del agente.

## Comprobaciones del host

- 169 pruebas de regresión del agente correctas; cinco pruebas adicionales del
  servicio de embeddings correctas. Las nueve comprobaciones focalizadas finales
  verifican contratos RAG, servicio, limpieza y seguimiento sin copiar el ejemplo.
- Suite completa de Backend/agente/cuentas: 127 pruebas correctas. Comprobación
  posterior de recuperación/API administrativa: 30 correctas, incluyendo los
  contratos del codificador, continuidad de lotes y retirada concurrente.
- Indexación real de doce revisiones de prueba con E5 y recuperación PostgreSQL
  correctas. Cinco recuperaciones de una consulta pertinente: 88–143 ms,
  mediana 100 ms. No incluyen inferencia generativa ni descarga inicial.
- Una única copia E5: RSS observado de 919024 KiB (aproximadamente 898 MiB)
  después de la calibración. Depende de bibliotecas, cachés y memoria del host;
  no se replica por trabajador.
- Calibración multilingüe real y grupo adicional según la tabla anterior.
  La repetición con la imagen final, después de verificar el reinicio sin red,
  reprodujo exactamente el informe de las 72 consultas, incluidos los umbrales.
- Prueba real Backend → E5 → pgvector → API del agente → llama.cpp → validación
  del Backend correcta: un ejemplo aprobado recibido, una inferencia, esquema y
  referencias validados. La repetición final tardó 57,10 s con prefijo reutilizado
  en caché; no representa la latencia de un prompt nuevo. El primer cliente agotó
  su límite de prueba de 240 s durante el prefill, que siguió ejecutándose.
  Se esperó su finalización antes de volver a comprobar, con un límite de 900 s.
  El resultado fue información insuficiente con cadena temática general sin
  atribución a plataformas; mejorar la aclaración temprana corresponde a la etapa 6.
- Imágenes finales de API y codificador construidas; arranque del codificador
  y acceso al modelo CPU verificados. Reinicio de E5 sin red, con pesos en
  caché, autenticación y salida normalizada de 384 dimensiones correctos.
  Ocho pruebas focalizadas de contratos, limpieza y codificador también pasaron
  ejecutadas sobre la imagen final de la API.
- Pruebas focalizadas del cliente: siete correctas; ESLint, diagnósticos,
  `makemigrations --check --dry-run` y Compose sin errores.

Las suites se solapan: no se suman los recuentos como casos independientes.
Las revisiones aprobadas y las bases de prueba son temporales. No se migró ni
alimentó la base activa, ni se cambió el modelo generativo seleccionado.
