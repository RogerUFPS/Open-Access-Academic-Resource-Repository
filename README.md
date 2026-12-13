# Repositorio y Agente Orientador de Recursos Académicos de Acceso Abierto

Aplicación de biblioteca para registrar, clasificar, publicar y consultar bases
de datos y revistas académicas. Incluye directorio público, panel administrativo,
cosecha de OpenAlex y DOAJ, monitoreo de enlaces, indicadores y un asistente con
inferencia local en CPU.

Esta guía describe el código y el [Compose actual](docker-compose.yml). La
configuración versionada no garantiza que un entorno particular esté operativo.
La preparación, el arranque y el mantenimiento del conjunto se documentan aquí;
ejecutar los comandos desde la raíz del repositorio.

## Funcionalidades implementadas

- Directorio con filtros, fichas de recursos y clasificación por programas
  académicos y áreas de conocimiento.
- Administración de recursos, catálogos, imágenes, licencias, validación,
  publicación y archivado lógico, con trazabilidad de cambios.
- Cuentas administrativas, permisos por acción, plantillas de permisos,
  recuperación de contraseña, MFA TOTP y relevo del superadmin.
- Cosechas manuales y programadas, filtros por proveedor, límites, pausa,
  reanudación y puntos de recuperación persistentes.
- Comprobación de enlaces, reintentos, alertas y notificaciones por correo.
- Indicadores con exportaciones CSV, Excel y PDF.
- Chat público anónimo, turnos asíncronos, consulta administrativa de
  conversaciones y estadísticas, y selección secuencial de modelos.
- Bitácora reciente en PostgreSQL y archivado semestral en Parquet cifrado en S3,
  con consulta histórica y gestión de anomalías.

## Componentes

| Carpeta | Tecnología y responsabilidad |
| --- | --- |
| [Frontend](Frontend/) | Next.js 16.3.6, React 19.2.8, Tailwind CSS 4 y TanStack Query |
| [Backend](Backend/) | Django >=5.1, Django REST Framework, API y Celery |
| [Agent](Agent/) | FastAPI, llama.cpp CPU/OpenBLAS, YAKE y E5 compartido; RAG en PostgreSQL |
| [AuditCompressor](AuditCompressor/) | FastAPI, DuckDB 2.0.1, Parquet y S3 |
| [Postgres](Postgres/) | PostgreSQL 18 Alpine con pgvector y script de copia remota |
| [RabbitMQ](RabbitMQ/) | Broker RabbitMQ 3.13 con persistencia |
| [RustFS](RustFS/) | Almacenamiento compatible con S3 |

El navegador usa Next.js y Django. Django envía trabajo a RabbitMQ: `worker`
consume `harvesting`, `agent-worker` consume `agent` y `agent-control` consume
`agent-control`, serializando los cambios de modelo. `agent-api` consulta a
`llama` en una red separada; solo se carga un modelo a la vez. El backend entrega
snapshots del catálogo publicado. AuditCompressor accede directamente a
PostgreSQL y RustFS para archivar y consultar auditoría.

El RAG supervisado conserva ejemplos aprobados, versiones y dependencias en
PostgreSQL con pgvector. Ver el [esquema de la etapa 2](Backend/docs/rag_etapa_2.md),
las [semillas e invalidación de la etapa 3](Backend/docs/rag_etapa_3.md), el
[panel de la etapa 4](Backend/docs/rag_etapa_4.md) y la
[recuperación E5 de la etapa 5](Backend/docs/rag_etapa_5.md).
La aprobación es humana: cambios relevantes del catálogo suspenden los ejemplos
afectados. Solo se recuperan revisiones aprobadas, activas, con dependencias
vigentes y un embedding actualizado del perfil configurado.

## Preparación local

Se necesita Docker Engine/Desktop con Compose que admita `env_file.required`,
acceso a registros de imágenes y Hugging Face, espacio para imágenes y pesos
GGUF y RAM adicional a los pesos para contexto y demás servicios. No requiere
GPU. Ejecutar estos comandos desde la raíz (Bash; en PowerShell usar `Copy-Item`):

```bash
cp Backend/.env.example Backend/.env
cp Backend/.migrate.env.example Backend/.migrate.env
cp Frontend/.env.example Frontend/.env
cp Agent/.env.example Agent/.env
cp Postgres/.env.example Postgres/.env
cp Postgres/.roles.env.example Postgres/.roles.env
cp RabbitMQ/.env.example RabbitMQ/.env
cp RustFS/.env.example RustFS/.env
cp AuditCompressor/.env.example AuditCompressor/.env
```

Editar las copias antes de arrancar:

| Configuración | Valores que deben concordar |
| --- | --- |
| PostgreSQL | Misma base `POSTGRES_DB`; `postgres:5432` y `DATABASE_SSLMODE=disable` en Django. En `Postgres/.roles.env`, asignar contraseñas distintas a `biblioteca_migrator`, `biblioteca_runtime` y `biblioteca_audit`; copiar cada una al archivo consumidor indicado en su plantilla |
| Desarrollo HTTP | Backend: `DJANGO_DEBUG=1`, `SECURE_DEPLOYMENT=0` para cookies sin `Secure`; frontend: `SECURE_DEPLOYMENT=0` |
| Correo y acceso inicial | Backend: `SECRET_KEY`, `SUPERADMIN_EMAIL`, `RESEND_API_KEY`, `DEFAULT_FROM_EMAIL` y `FRONTEND_LOGIN_URL=http://localhost:3000/admin/login` |
| RabbitMQ | Credenciales del broker iguales a las de `CELERY_BROKER_URL` del backend |
| Agente | Backend: `AGENT_URL=http://biblioteca-agent:8000`, `AGENT_DEFAULT_MODEL` (`qwen`, `qwen3` o `qwen35`); `AGENT_SERVICE_API_KEY` debe coincidir con `AGENT_API_KEY` de la API privada y del codificador |
| Programador | Backend: `SCHEDULER_API_URL=http://backend:8000` y un `SCHEDULER_API_TOKEN` propio |
| Imágenes | Backend: credenciales RustFS coincidentes, `S3_ENDPOINT=http://rustfs:9000`, `S3_PUBLIC_ENDPOINT=http://localhost:9000`, bucket `imagenes` |
| Auditorías | AuditCompressor: datos `DATABASE_*` de la misma base, credenciales S3 de RustFS, bucket `auditorias`, `AUDIT_ENCRYPTION_KEY`; misma `AUDIT_COMPRESSOR_API_KEY` en el backend |
| Frontend | URL pública `http://localhost:8000`, interna `http://backend:8000`, cookies coincidentes con Django y `CSP_IMG_SRC=http://localhost:9000` |

Las plantillas contienen marcadores y algunos comentarios heredados. **No
existen los perfiles `localdb`, `localdb-sync` ni `local-agent`**: PostgreSQL y
el agente forman parte del arranque normal. Los valores `POSTGRES_*` del backend
prevalecen sobre `DATABASE_*`. El archivo opcional `Backend/.agent.env` se carga
después de `Backend/.env` y puede sobrescribir valores.

### Secretos y conexión del frontend

Para generar `AUDIT_ENCRYPTION_KEY` (32 bytes aleatorios en base64):

```bash
docker run --rm python:3.12-slim \
  python -c 'import base64, secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())'
```

Conservar esa clave junto al respaldo de los snapshots: perderla impide leer
las auditorías cifradas con ella. AuditCompressor necesita lectura de la base y
permiso `DELETE` sobre las fuentes con offload.

El frontend usa `NEXT_PUBLIC_API_URL` para consultas públicas desde el navegador
y `BACKEND_INTERNAL_URL` para el servidor y los rewrites. El cliente
administrativo usa rutas del mismo origen y las Server Actions gestionan las
mutaciones de cuentas, cosechas y control del agente. Las acciones necesitan
`BACKEND_INTERNAL_URL` o `NEXT_PUBLIC_API_URL`; los correos de acceso necesitan
`FRONTEND_LOGIN_URL` con la URL pública del inicio de sesión. Configurar CORS y CSRF
para el origen del frontend y conservar las barras finales de las rutas Django.

En HTTPS, coordinar `__Host-sessionid` y `__Host-csrftoken` en frontend y backend,
con `SECURE_DEPLOYMENT=1`. `TRUST_FORWARDED_PROTO=1` en el frontend requiere un
proxy de confianza que reescriba esa cabecera. La CSP se genera por petición;
`CSP_REPORT_ONLY=1` permite probarla y `CSP_IMG_SRC` admite los orígenes de las
imágenes. Las claves privadas no deben exponerse como `NEXT_PUBLIC_*`.

## Construcción y arranque

```bash
docker compose --env-file Agent/.env build
docker compose --env-file Agent/.env up -d
docker compose ps -a
docker compose logs --tail=100 postgres-init rustfs-init backend-init backend agent-api llama audit-compressor
```

El archivo `docs/manual-despliegue.md` incluye el procedimiento
para volúmenes existentes, respaldo y restauración.

`postgres-init` aprovisiona pgvector y los roles locales. `backend-init` aplica
migraciones, concede los permisos de ejecución, instala la imagen temporal compartida,
importa e indexa el corpus RAG autorizado de entrega y ejecuta
`bootstrap_superadmin`. En una base
nueva necesita Resend operativo: envía la contraseña temporal a `SUPERADMIN_EMAIL`;
si falla el envío, el backend queda bloqueado por esa dependencia. El primer
acceso exige cambio de contraseña e inscripción MFA. Las migraciones incluyen
cuentas internas, catálogos y recursos iniciales; no se parte de una base vacía.
`rustfs-init` crea los buckets antes de la carga de imágenes. Una instalación nueva incluye
DOAJ y OpenAlex publicadas, las revistas migradas que cumplen las reglas de
publicación y 71 ejemplos RAG aprobados. Los enlaces registrados como no
disponibles impiden publicar sus revistas. Los administradores deben sustituir
la imagen temporal por las imágenes propias. Véase la
[preparación de entrega](Backend/docs/rag_entrega_inicial.md).

La primera carga del agente descarga Qwen3-4B-Instruct-2507 Q4_K_M (aproximadamente
2,5 GB). `/health` indica vida del proceso y `/ready` disponibilidad del modelo.
`worker` y `beat` esperan también a `backend-init`. El primer arranque espera
la preparación de E5 y su indexación; el límite se configura mediante
`RAG_BOOTSTRAP_TIMEOUT_SECONDS` en `Backend/.env`. Un fallo de preparación
detiene la inicialización y permite reintentar sin duplicar contenido.

Los entornos de cada servicio se leen mediante `env_file`. La interpolación
`${...}` del Compose y los argumentos de construcción del frontend se toman de
la terminal o de los archivos pasados con `--env-file`. Para personalizar el
frontend, añadir `--env-file Frontend/.env` después de `--env-file Agent/.env`
en la invocación de Compose y reconstruir la imagen.

## Accesos y persistencia

| Acceso desde el equipo | Dirección |
| --- | --- |
| Aplicación / panel | `http://localhost:3000` / `http://localhost:3000/admin/login` |
| API Django | `http://localhost:8000/api/` (prefijo de módulos) |
| Swagger / esquema | `http://localhost:8000/api/docs/` / `http://localhost:8000/api/schema/` |
| Agente, diagnóstico privado | `http://127.0.0.1:8001/health` y `/ready` |
| PostgreSQL | `127.0.0.1:5433`, ajustable con `LOCAL_POSTGRES_PORT` |
| RustFS S3 / consola | `http://localhost:9000` / `http://localhost:9001` |

Los puertos publicados se enlazan a `127.0.0.1`. RabbitMQ, llama.cpp y
AuditCompressor no publican puertos al equipo. Los volúmenes conservan base,
broker, objetos, pesos y selección del modelo. `stop` y `down` conservan los
volúmenes; `down -v` elimina datos. Los volúmenes del agente tienen nombres
explícitos configurables en [su plantilla](Agent/.env.example).

## Operación del conjunto

Para detener y volver a iniciar todos los servicios conservando datos:

```bash
docker compose --env-file Agent/.env stop
docker compose --env-file Agent/.env up -d
```

Tras cambiar código o variables de entorno, reconstruir y recrear el conjunto:

```bash
docker compose --env-file Agent/.env up -d --build --force-recreate
docker compose ps -a
```

Revisar que `backend-init` y `rustfs-init` hayan terminado correctamente y que
los servicios permanentes estén activos. Los entornos cambiados requieren
recrear los contenedores. Cambiar las credenciales iniciales de PostgreSQL o
RabbitMQ no modifica usuarios ya almacenados en sus volúmenes.

### Modelos y catálogo del agente

| Identificador | Modelo GGUF Q4_K_M | Perfil |
| --- | --- | --- |
| `qwen` (predeterminado) | Qwen3-4B-Instruct-2507 | [qwen.env](Agent/deploy/models/qwen.env) |
| `qwen3` | Qwen3-4B | [qwen3.env](Agent/deploy/models/qwen3.env) |
| `qwen35` | Qwen3.5-4B | [qwen35.env](Agent/deploy/models/qwen35.env) |

El módulo de IA del panel permite cambiar de modelo. El controlador espera a
los turnos admitidos, libera el modelo anterior y carga el destino. La selección
persiste en `agent-data`; los pesos permanecen en disco. `MODEL_ENV_FILE` elige
el perfil inicial y `AGENT_MODEL_ROUTER=true` habilita los cambios sin recrear
contenedores. Un despliegue antiguo no debe usar simultáneamente esos volúmenes.

El contexto configurado es de 8192 tokens y un slot de inferencia. La API admite
varias consultas, pero no implica varios modelos residentes. La inferencia CPU
puede tardar minutos: `AGENT_INFERENCE_TIMEOUT_SECONDS=1800` limita cada
inferencia y `AGENT_TIMEOUT_SECONDS=5400` en Django limita la consulta completa.
Los parámetros se describen en [Agent/.env.example](Agent/.env.example).

Django sincroniza snapshots del catálogo publicado y envía el estado del turno
anterior. El agente clasifica la intención, resuelve filtros y relaciones y
construye consultas para orientar hacia fuentes; no incorpora automáticamente
el texto completo de artículos ni entrena con los chats.

Los ejemplos se proponen y aprueban en `/admin/ejemplos-agente`, con permisos
separados. La aprobación solicita indexación en segundo plano; beat recupera
trabajos pendientes. El servicio `agent-embeddings` carga una sola copia CPU de
Multilingual-e5-small, compartida por los trabajadores del Backend, y conserva
los pesos en `agent-embeddings-cache`. La consulta y los textos no se almacenan
allí ni se usan para entrenar el modelo.

El Backend codifica la consulta una vez, busca en pgvector y comprueba
dependencias por lotes. Entrega hasta tres ejemplos pertinentes por fase:
aclaración, recomendación y abstención. El agente los utiliza
como guías, sin copiar temas, filtros ni relaciones. Si faltan ejemplos elegibles,
el codificador está ocupado/no disponible o la similitud no alcanza los límites
calibrados, se continúa sin RAG. La indexación manual e idempotente se ejecuta con:

```bash
docker compose exec backend python manage.py index_rag_examples
```

La [etapa 5](Backend/docs/rag_etapa_5.md) documenta calibración, límites de texto,
configuración de los `.env`, despliegue y pruebas. El índice FTS5, su carga local
y sus archivos de ejemplos fueron retirados; no se importan como aprobaciones.

### Imágenes y auditoría

`rustfs-init` crea `imagenes` con descarga anónima y `auditorias` sin acceso
anónimo configurado. Los nombres están definidos en Compose: cambiar solo
`S3_BUCKET` no crea otro bucket. Respaldar tanto PostgreSQL como los objetos
RustFS; copiar la base no copia imágenes ni snapshots.

Las fuentes de archivado están en
[config.yaml](AuditCompressor/config/config.yaml). `auditlog` archiva y elimina
de PostgreSQL solo después de verificar la copia (offload). `superadmin_events`
archiva sin borrar (`offload: false`) por las protecciones de su tabla. Los
periodos son `[start_date, end_date)` en la zona configurada. Las anomalías con
registros nuevos en semestres cerrados requieren decisión del usuario.
AuditCompressor ejecuta un solo worker porque su bloqueo es local al proceso;
su `/health` no comprueba conectividad a base/S3 ni la clave de cifrado.

### Copia opcional desde PostgreSQL remoto

[Postgres/sync-from-remote.sh](Postgres/sync-from-remote.sh) lee el esquema
`public` remoto y **borra y recrea la base local** antes de restaurarlo. No forma
parte del arranque normal. Completar `REMOTE_DATABASE_*` y `POSTGRES_*` en el
entorno de PostgreSQL; los clientes `pg_dump` deben ser compatibles con la
versión remota. Base y usuario locales solo admiten letras, números y `_`.

Solo si se quiere reemplazar la base local, con los entornos preparados:

```bash
docker compose --env-file Agent/.env stop
docker compose --env-file Agent/.env up -d postgres
docker compose cp Postgres/sync-from-remote.sh postgres:/tmp/sync-from-remote.sh
docker compose exec postgres sh /tmp/sync-from-remote.sh
docker compose --env-file Agent/.env up -d
```

La base remota solo se lee; los cambios locales se pierden. La copia puede
incluir usuarios y sesiones; los workers reactivados pueden ejecutar tareas
pendientes y enviar correos. El arranque aprovisiona los roles locales y aplica
las migraciones sobre la copia. `LOCAL_POSTGRES_IMAGE` no migra volúmenes entre
versiones mayores.

## Automatización y pruebas

Mantener una sola instancia de `beat`. Su horario es UTC: reconciliación del
agente cada 30 s, reconciliación RAG cada 2 min, cosechas pendientes cada 5 min, enlaces cada 4 h, enlaces
fallidos cada 15 min y auditoría diariamente a las 03:00. Los semestres se
interpretan en `America/Bogota`, con 7 días de gracia por defecto. Scheduler
usa una cuenta interna creada por migración y un token, sin ID de usuario en
el entorno.

Los únicos perfiles actuales son `test` y `agent-smoke`. Con el conjunto
preparado, las comprobaciones habituales son:

```bash
# Agente sin descargar ni cargar modelos.
docker compose --env-file Agent/.env --profile test run --build --rm --no-deps agent-tests
# Subconjunto Django; exportar previamente POSTGRES_USER y POSTGRES_PASSWORD
# de un rol de pruebas en un clúster aislado.
docker compose --profile test run --rm --no-deps \
  -e POSTGRES_USER -e POSTGRES_PASSWORD backend-tests
```

Las pruebas Django requieren un usuario capaz de crear la base de pruebas.
`backend-tests` solo ejecuta `apps.agent`, `apps.account.tests` y
`apps.scheduler.tests`. `DJANGO_TESTING=1` activa SQLite, pero no sustituye las
pruebas completas en PostgreSQL, cuyas migraciones usan funciones y triggers.

Pruebas adicionales desde la raíz:

```bash
# Inferencia real; carga el modelo y usa un catálogo de prueba.
docker compose --env-file Agent/.env run --build --rm agent-smoke
# AuditCompressor: montar los tests, ausentes en la imagen de producción.
docker compose run --rm --no-deps -v "./AuditCompressor/tests:/app/tests:ro" audit-compressor python -m unittest discover -s tests -v
# Frontend: Node.js 22 actualizado, pnpm 12.11.2 y dependencias instaladas.
(cd Frontend && pnpm lint && node --test tests/*.test.mjs)
```

Los evaluadores de [Agent/tests/evaluation](Agent/tests/evaluation/) necesitan
un snapshot propio; los datos de evaluaciones locales no están versionados.
Las pruebas de funcionamiento no demuestran exactitud académica de los modelos.

## Incidencias conocidas en la revisión

- Para construir AuditCompressor, revisar la compatibilidad de las dependencias
  binarias de DuckDB y de las extensiones `postgres` y `httpfs` con la CPU y
  arquitectura del servidor.
- Existe el script de sincronización remota de PostgreSQL, pero ya no el
  servicio `postgres-sync`; su ejecución manual está descrita arriba.
- Si el directorio público falla, revisar CORS y publicación de recursos. Si
  fallan sesión/CSRF, comprobar cookies, orígenes y protocolo HTTP/HTTPS. Si
  faltan imágenes, revisar `S3_PUBLIC_ENDPOINT`, acceso al bucket y CSP.
- RabbitMQ reserva un umbral de disco libre de `1GB`; revisar espacio y logs
  cuando deje de aceptar publicaciones.
- Para una cola de cosecha existente sin prioridad, consultar el
  [despliegue de la cola de monitoreo](Backend/docs/MONITOREO_ENLACES.md#despliegue-de-la-cola).
