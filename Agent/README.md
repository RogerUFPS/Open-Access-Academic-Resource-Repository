# Agente de Biblioteca

Servicio privado FastAPI + llama.cpp en CPU, herramientas Python, YAKE y
recuperación supervisada en PostgreSQL/pgvector y embeddings E5 compartidos. El Backend sigue siendo la entrada pública y sincroniza el catálogo
real mediante snapshots privados. Se conservan los prompts, la política
disciplinar, el modo `stable`, los contratos y la orquestación del agente.

## Ejecución en CPU

Crear `.env` desde [.env.example](.env.example), con una clave privada propia.
Todos los comandos de Docker se ejecutan desde la raíz del repositorio:

```bash
cp Agent/.env.example Agent/.env
docker compose --env-file Agent/.env up --build -d agent-api
docker compose logs -f llama agent-api
curl http://127.0.0.1:8001/health
```

El primer arranque descarga Qwen3-4B-Instruct-2507 GGUF Q4_K_M (~2,5 GB) en el volumen `llama-cache`.
Reservar memoria adicional a los pesos para la caché de contexto y margen para
el sistema y los demás servicios. No requiere GPU, CUDA, vLLM ni Modal. La imagen
oficial de llama.cpp está fijada por digest en [Dockerfile](Dockerfile).
Se añade el plugin OpenBLAS compilado con el mismo commit del servidor para
acelerar prefill en CPU. La construcción usa dos etapas: los compiladores no
forman parte de la imagen final. `LLAMA_ARG_THREADS_BATCH` controla los hilos de prefill, incluido BLAS (4 por
defecto). El único [Compose](../docker-compose.yml) construye y conecta ambos
servicios mediante los targets `api` e `inference` del mismo Dockerfile. El target
`embeddings` sirve E5 en `agent-embeddings`, con una sola instancia CPU y pesos
persistentes. Las revisiones aprobadas y su recuperación pertenecen al Backend;
la API del agente recibe hasta tres ejemplos por fase y solicitud. No mantiene
un índice local ni carga ejemplos desde archivos. Ver la
[etapa 5](../Backend/docs/rag_etapa_5.md).

La aclaración temprana conserva el estado por búsqueda de cada chat, con un
máximo de dos rondas y sin repetir preguntas. Una consulta nueva reinicia ese
ciclo. El contrato público se mantiene; ver el alcance y las comprobaciones de
la [etapa 6](../Backend/docs/rag_etapa_6.md).

La [etapa 7](../Backend/docs/rag_etapa_7.md) planifica grupos conceptuales y
variantes mediante un [vocabulario revisable](resources/search/equivalents-v1.json)
separado del RAG. Las propuestas del generador sin respaldo conservan el
original; no se usa similitud como prueba de equivalencia. Se generan hasta
tres cadenas por plataforma según sus operadores y agrupación declarados,
con orientación general cuando la cobertura sea parcial o insuficiente.
Los grupos alternativos usan `OR` y los conceptos distintos, `AND`, según la
sintaxis registrada. Si no hay una declaración, se admiten `AND`, `OR`, `NOT`
y paréntesis. Una lista registrada de operadores se respeta tal cual. Los
campos de título, año, idioma y otros requieren plantillas explícitas. La
cadena general conserva los operadores que requiere la consulta.
El planificador busca siempre ocho expresiones temáticas
distintas, excluyendo operadores, filtros y flexiones repetidas. Si el
vocabulario o la sintaxis no permiten ocho sin perder el alcance, devuelve la
mejor consulta más corta. El tesauro UNESCO aporta equivalencias vinculadas al
mismo concepto y términos relacionados como sugerencias separadas.

La [etapa 8](../Backend/docs/rag_etapa_8.md) documenta la validación final del
chat, las respuestas reales, los tiempos y la memoria en CPU, junto con las
limitaciones observadas y la limpieza del servicio.

El agente forma parte del arranque general: `docker compose up -d` levanta también
`agent-api` y `llama`, sin activar perfiles. El servidor de inferencia no publica
puertos al host. La API privada escucha en `127.0.0.1:8001`. Para arrancar todo
el conjunto, omitir `agent-api` del comando anterior. Para detener únicamente
el agente: `docker compose stop agent-api llama`.

Los volúmenes `llama-cache` y `agent-data` reutilizan por defecto los nombres
del despliegue anterior (`biblioteca-agent_llama-cache` y
`biblioteca-agent_agent-data`). `AGENT_MODELS_VOLUME` y `AGENT_DATA_VOLUME`
permiten elegir otros. No ejecutar simultáneamente el despliegue antiguo y el
nuevo sobre esos volúmenes. No usar `down -v` si se desean conservar los datos.

Si todavía existe el despliegue independiente, antes del primer arranque detener
y eliminar sus contenedores `biblioteca-agent-api-1` y `biblioteca-agent-llama-1`
(proyecto Compose `biblioteca-agent`), sin eliminar volúmenes. Ambos despliegues
pueden competir por el mismo puerto y los mismos volúmenes. El Compose raíz
deriva el nombre del proyecto de la carpeta si no se indica `COMPOSE_PROJECT_NAME`
o `-p`. Para acceder al servidor de inferencia usa `docker compose exec llama`
desde la raíz, independientemente del nombre del contenedor.

## Configuración del Backend

En `Backend/.env`, configurar `AGENT_URL=http://biblioteca-agent:8000`
para el Compose raíz y `AGENT_SERVICE_API_KEY` con el mismo valor de
`AGENT_API_KEY`. La API privada y el codificador rechazan peticiones protegidas
si falta la clave. Mantener `agent-worker` y `agent-control`: siguen procesando
consultas y sustituciones de modelo; son trabajadores de tareas, no réplicas de
inferencia. Para Backend en el host y agente en Docker,
usar `AGENT_URL=http://127.0.0.1:8001`. Las variables antiguas
`AGENT_QWEN_URL`, `AGENT_GLM_URL`, `AGENT_LLAMA_URL` y las credenciales de Modal
ya no se utilizan.

CPU puede necesitar varios minutos por consulta. `AGENT_INFERENCE_TIMEOUT_SECONDS`
limita **cada inferencia**, mientras `AGENT_TIMEOUT_SECONDS` del Backend limita
**la consulta completa**, que puede incluir varias inferencias. Ajustar ambos al
hardware y la carga; se recomienda empezar con 1800 y 5400 segundos respectivamente.

## Modelos disponibles

Solo se admiten tres modelos, todos en GGUF Q4_K_M:

| Identificador | Modelo | Perfil |
| --- | --- | --- |
| `qwen` (predeterminado) | Qwen3-4B-Instruct-2507 | [qwen.env](deploy/models/qwen.env) |
| `qwen3` | Qwen3-4B | [qwen3.env](deploy/models/qwen3.env) |
| `qwen35` | Qwen3.5-4B | [qwen35.env](deploy/models/qwen35.env) |

Qwen es la primera opción por su entrenamiento para instrucciones, uso de
herramientas y funcionamiento sin razonamiento extendido. Esta selección no
constituye una evaluación comparativa de exactitud académica. Los modelos antiguos
ya no son seleccionables; sus pesos previamente descargados no se borran del disco
automáticamente. Cada modelo conserva su plantilla nativa de conversación.
`LLAMA_ARG_MMPROJ_AUTO=0` evita cargar el proyector visual de Qwen3.5: el agente
solo utiliza texto.

La API y el router comparten estos perfiles. `MODEL_ENV_FILE` selecciona el
perfil inicial; por defecto `Agent/deploy/models/qwen.env`. En una instalación
nueva, usa el mismo alias en `AGENT_DEFAULT_MODEL` del Backend. La selección activa
se guarda en `agent-data` y se restaura al reiniciar; las selecciones retiradas
vuelven a Qwen. `AGENT_MODEL_ROUTER=true` habilita la sustitución sin recrear
contenedores. El panel administrativo permite seleccionar uno de los tres.

El controlador espera a que terminen los turnos aceptados, libera el modelo
anterior y carga el destino. Solo un modelo permanece en RAM (`--models-max 1`);
los demás permanecen en disco. No hay carga automática por una petición al
modelo. El cambio vacía las cachés de inferencia y verificaciones, conservando
el catálogo, el historial y el estado estructurado de las conversaciones.

Todos los parámetros se editan en `Agent/.env`, siguiendo [.env.example](.env.example).
Compose los lee con `env_file`, sin bloques `environment`. `LLAMA_API_KEY` referencia
`${AGENT_INFERENCE_API_KEY}` en ese archivo. Para la interpolación de puertos,
volúmenes y perfil inicial, pasar `--env-file Agent/.env` al Compose raíz.

Se mantienen los prompts, herramientas forzadas, política disciplinar y contratos.
El contexto es de 8192 tokens, un slot y CPU con OpenBLAS. `LLAMA_ARG_CTX_SIZE`,
`LLAMA_ARG_N_PARALLEL`, `LLAMA_ARG_THREADS_BATCH`, `LLAMA_ARG_BATCH` y
`LLAMA_ARG_UBATCH` se configuran en el `.env`. Cambiar de modelo puede cambiar
la calidad de las decisiones; una prueba de funcionamiento no demuestra
que los tres tengan la misma exactitud.

El endpoint privado `POST /v1/control/switch` recibe `{"model_name":"qwen3"}`.
Requiere cero consultas admitidas; después de comprobar `/ready`, el Backend
reanuda el servicio mediante `/v1/control/resume`. `/health` indica vida del proceso.

## Verificación

Las dependencias de los dos servicios Python se mantienen en un único
[pyproject.toml](pyproject.toml): `api` instala el cliente generativo y YAKE;
`embeddings` instala Sentence Transformers y PyTorch CPU. Docker selecciona el
grupo correspondiente. No se instala PyTorch en la API ni se carga E5 dentro
del agente. Para desarrollo, usar `pip install '.[api]'` desde esta carpeta;
el código se ejecuta con `PYTHONPATH=src`. Para el encoder, instalar primero
`torch==2.8.0` desde `https://download.pytorch.org/whl/cpu` y después
`pip install '.[embeddings]'`, como hace el Dockerfile.

```bash
docker compose --env-file Agent/.env --profile test run --build --rm --no-deps agent-tests
```

Estas pruebas no requieren descargar un modelo. La prueba real de inferencia
se ejecuta por separado:

```bash
docker compose --env-file Agent/.env run --build --rm agent-smoke
```

También puede ejecutarse el script desde el host con las dependencias instaladas
y la URL y clave privadas.

La [verificación final](tests/evaluation/final_integration.py) comprueba las
vistas del chat, la persistencia de turnos, el cliente real, E5 y llama.cpp.
Requiere una base **temporal** migrada y preparada con `prepare_delivery_rag`;
crea conversaciones y no debe ejecutarse sobre datos de usuarios. Desde
`Backend/`, con la conexión y las URLs de los servicios de prueba configuradas:

```bash
python ../Agent/tests/evaluation/final_integration.py --live \
  --database-name biblioteca_validation --output /tmp/agent-final.jsonl \
  --clarification
```

El archivo de salida debe ser nuevo. Guarda cada payload antes de comprobarlo,
incluido su análisis privado, y conserva el estado realmente persistido para
los seguimientos. `--clarification` añade tres turnos para verificar el límite
de dos rondas con el generador real. El proceso invoca el trabajador directamente;
la entrega por RabbitMQ y la interfaz del navegador requieren su propio despliegue.
`--skip-search` permite repetir catálogo y aclaraciones cuando ya se conserva la
evidencia de la búsqueda y sus filtros; el registro indica explícitamente que
esa ejecución parcial no volvió a probar la búsqueda inicial.

Con el agente del Compose principal ya levantado, la prueba de sustitución
real se lanza desde la raíz del repositorio:

```bash
python3 Agent/tests/evaluation/switch_cpu.py --snapshot /ruta/al/catalogo-publico.json
```

Usa el cliente del Backend, ejecuta una consulta en Qwen y otra en Qwen3.5, restaura
Qwen y comprueba los contratos. Registra los PID, el máximo de modelos residentes
y que la API y el router no se reinicien en `data/validacion-cambio-modelo`.
Requiere indicar un snapshot público con `--snapshot`.
No escribe chats ni modifica la base de datos. La primera ejecución descarga los
pesos de Qwen3.5 y puede tardar considerablemente en CPU.
Ver [smoke_cpu.py](tests/smoke_cpu.py) para sus argumentos. Sin catálogo explícito
el servicio no usa datos artificiales de producción. Los catálogos de pruebas
solo se usan al invocar las pruebas.

## Comprobación breve de los tres modelos

Con `agent-api` saludable y sin consultas en curso:

```bash
docker compose --env-file Agent/.env run --rm --no-deps agent-smoke python /app/tests/smoke_light_models.py
```

Carga cada modelo secuencialmente y comprueba una herramienta forzada, argumentos
JSON válidos, disponibilidad y un único modelo residente. Restaura Qwen al
terminar. No muestra respuestas ni mide exactitud académica. La primera ejecución
descarga los tres archivos de pesos y puede tardar más que las siguientes.

Los evaluadores de [tests/evaluation](tests/evaluation) siguen disponibles para
ensayos amplios, con un snapshot público propio. El evaluador CPU usa por defecto
los tres perfiles actuales y conserva la configuración de producción.
