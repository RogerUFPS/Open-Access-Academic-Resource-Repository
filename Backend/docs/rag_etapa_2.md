# RAG supervisado: esquema, permisos y migraciones

Etapa 2 del [plan](../../Agent/docs/plan_mejoras_agente.md). Esta entrega prepara
la persistencia; no conecta la recuperación al agente ni carga ejemplos.

La carga de borradores y la invalidación posterior se documentan en la
[etapa 3](rag_etapa_3.md); este informe conserva el alcance y los resultados de
la etapa 2.

## Datos y revisiones

Los modelos se definen en [rag_models.py](../apps/agent/rag_models.py) y se
exportan desde [models.py](../apps/agent/models.py).

| Modelo | Responsabilidad |
| --- | --- |
| `RagExample` | UUID, clave estable única, estado borrador/aprobado/suspendido/retirado y referencia a la revisión aprobada vigente. |
| `RagRevision` | Número único por ejemplo; mensaje, contexto, respuesta esperada, guía, idioma, fase y alcance general/editorial. Incluye huella SHA-256 del contenido, proponente y metadatos de aprobación. |
| `RagDependency` | Tipo de entidad o relación del catálogo, ID local y clave de origen para identificación estable. El índice por tipo e ID prepara la invalidación selectiva. |
| `RagEmbedding` | Vector de 384 componentes, modelo, revisión del modelo y huella del contenido al que corresponde. Un vector por versión de ejemplo/modelo/revisión del modelo. |
| `RagReviewEvent` | Autor y fecha de cada propuesta y aprobación, vinculados a su revisión. |

Las claves de origen todavía no se generan ni resuelven automáticamente: eso
pertenece a las semillas de la etapa 3. Las referencias de dependencia no son
claves foráneas al catálogo: permiten conservar la referencia histórica si el
objeto se elimina físicamente. La aprobación verifica que el objeto exista y
sea válido. No se permite un modelo arbitrario fuera de la lista explícita.

Se admiten ejemplos de aclaración, recomendación y abstención. El esquema no
impone un texto de respuesta exacto ni copia el contrato JSON del agente como
única forma de ejemplo: la revisión humana comprobará su corrección semántica.

Las revisiones se conservan como versiones inmutables mediante las operaciones
de modelo; las aprobaciones se realizan desde el servicio de dominio. Al
proponer una corrección, la revisión aprobada anterior permanece vigente. Al
aprobar la nueva, se cambia la referencia activa conservando la anterior y sus
metadatos. La huella permite distinguir contenido nuevo sin calcular embeddings
durante las migraciones.

Las restricciones SQL cubren unicidad, numeración positiva, estados del ejemplo,
metadatos obligatorios de aprobación y presencia de una revisión activa para un
ejemplo aprobado. La pertenencia de esa revisión al ejemplo y la validez del
catálogo se comprueban en el servicio. Las escrituras mediante SQL o
`QuerySet.update()` son operaciones internas de confianza: no sustituyen al
servicio ni proporcionan por sí solas revisión humana. No se expone CRUD directo
de estos modelos en esta etapa.

## Permisos y aprobación

La [matriz existente](../apps/account/permissions.py) incorpora
`agent.rag-examples.view`, `propose` y `approve`. Los usuarios y presets existentes
no reciben permisos nuevos automáticamente. La regla existente que concede
lectura al conceder escritura también aplica aquí.

[RagExamplePermission](../apps/agent/rag_permissions.py) prepara el contrato HTTP
del futuro módulo: crear/corregir requiere `propose`; aprobar, suspender o retirar
requiere `approve`. Todavía no hay endpoints ni interfaz administrativa nueva.

Los servicios [propose_revision y approve_revision](../apps/agent/rag_services.py)
comprueban los permisos efectivos, rechazan actores inactivos o con cambio de
contraseña pendiente y usan transacciones y bloqueos de fila para versionar y
aprobar. Una misma persona puede realizar ambas acciones si posee ambos permisos.

La aprobación:

1. Exige que la revisión siga pendiente y no sustituya una aprobación más nueva.
2. Permite guías generales sin dependencias; exige dependencias explícitas para
   ejemplos editoriales y rechaza mezclarlas con alcance general.
3. Comprueba las dependencias y los extremos de las relaciones: registros vivos,
   plataformas publicadas y revistas activas con fecha de validación, conforme
   al catálogo publicado actual del Backend.
4. Registra aprobador, fecha y evento, y cambia la revisión activa atómicamente.

Publicar una revista no aprueba el ejemplo. La comprobación del catálogo ocurre
durante la aprobación, no en cada consulta del agente. La suspensión automática
por cambios posteriores se implementará en la etapa 3; aún no se debe conectar
este almacenamiento a recuperación en producción.

## PostgreSQL y despliegue

[Postgres/Dockerfile](../../Postgres/Dockerfile) añade pgvector 0.8.2 a la misma
base `postgres:18-alpine`, con compilación portable sin instrucciones nativas del
host. La imagen final incluye la biblioteca y los archivos SQL de la extensión;
no las herramientas de compilación. El [Compose](../../docker-compose.yml)
construye esta imagen para su servicio `postgres`, conservando volumen, ruta de
datos, puerto y configuración mediante el entorno existente.

No se recrea el PostgreSQL que ya esté en ejecución como parte de estas pruebas.
En la próxima actualización del conjunto hay que reconstruir las imágenes
`postgres` y del Backend (incluido `backend-init`) antes de ejecutar las nuevas
migraciones. No cambiar la versión mayor de PostgreSQL ni eliminar el volumen.
Si se usa `LOCAL_POSTGRES_IMAGE`, la imagen seleccionada debe incluir pgvector:
el nombre de la variable por sí solo no instala la extensión.

La migración [0003_vector_extension](../apps/agent/migrations/0003_vector_extension.py)
comprueba disponibilidad y habilita `vector` antes de que
[0004_rag_schema](../apps/agent/migrations/0004_rag_schema.py) cree las tablas.
Una extensión existente se reutiliza. Revertir el módulo no elimina una
extensión que otros módulos puedan utilizar. Revertir el esquema elimina sus
tablas: usar copia de seguridad para cualquier rollback con datos reales.

En PostgreSQL gestionado, el proveedor debe instalar/ofrecer pgvector y permitir
su habilitación, o habilitarlo antes con un rol autorizado. No basta una versión
de PostgreSQL. La migración falla con una explicación si no está disponible;
no convierte vectores a JSON ni simula almacenamiento vectorial en producción.

No se descarga ni carga E5 en esta etapa. Su dimensión prevista es 384; el
esquema y el cliente se basan en la [integración Django de pgvector](https://github.com/pgvector/pgvector-python)
y la [configuración oficial del modelo](https://huggingface.co/intfloat/multilingual-e5-small/blob/main/config.json).
La instalación de la extensión sigue la [documentación de pgvector](https://github.com/pgvector/pgvector/tree/v0.8.2).

SQLite permanece disponible para pruebas de reglas. La migración omite allí la
extensión; SQLite no valida el comportamiento vectorial de PostgreSQL. Las
pruebas de distancia y dimensión SQL se realizan exclusivamente sobre PostgreSQL.

## Verificación

[test_rag.py](../apps/agent/tests/test_rag.py) cubre permisos, transacciones de
propuesta/aprobación, publicación, dependencias eliminadas, historial, revisiones
inmutables y dimensiones/huellas de embeddings. No usa embeddings generados:
los vectores son fixtures numéricas para verificar almacenamiento y distancia.

[test_rag_migrations.py](../apps/agent/tests/test_rag_migrations.py) simula la
versión anterior del esquema con catálogo, relaciones, permisos y un chat
histórico. Aplica las migraciones nuevas y comprueba que no cambien esos datos,
que no se creen ejemplos automáticamente y que `vector(384)` exista. La creación
de la base de pruebas ejecuta además todas las migraciones desde cero.

Resultados del 2026-12-04:

| Comprobación | Resultado |
| --- | --- |
| Construcción de la imagen PostgreSQL Alpine con pgvector 0.8.2 | Correcta. |
| Construcción de la imagen Backend con pgvector-python 0.4.1 | Correcta. |
| Creación limpia de una base PostgreSQL 18 con todas las migraciones | Correcta; incluye `vector` y las cinco tablas RAG. |
| Suite `apps.agent apps.account.tests` sobre PostgreSQL aislado | 76 pruebas correctas, 38,331 s de ejecución de pruebas, sin contar la carga inicial de migraciones. |
| Repetición focalizada tras reforzar la inmutabilidad y añadir el caso de extensión ausente | 16 pruebas correctas, 3,092 s. Incluye rollback/reaplicación del esquema y preservación de datos anteriores. |
| Reglas del RAG sobre SQLite, sin red | 14 pruebas correctas, 0,569 s. No sustituye la comprobación vectorial de PostgreSQL. |
| `makemigrations --check --dry-run` | Sin cambios pendientes. |
| `manage.py check`, `docker compose config --quiet` y `git diff --check` | Sin errores. |

Los dos recuentos de pruebas se solapan: no son 92 pruebas distintas. Las bases
se crearon en un contenedor temporal con almacenamiento en memoria, sin puertos
publicados y con red interna. No se copió ni migró la base activa.

Durante la verificación se corrigió la inicialización de `hints` que Django 6.1
requiere y que la operación de pgvector-python 0.4.1 no inicializa. También se
adaptó la limpieza de la prueba de migración a
[SuperadminEventsFlushMixin](../apps/core/testing.py), conservando la protección
de auditoría existente fuera de la limpieza de pruebas.

La base activa y un proveedor de nube no se han migrado. La validación semántica
de ejemplos, la invalidación selectiva, las semillas, la interfaz y la
recuperación vectorial siguen pendientes en sus etapas. La presencia de tablas
y vectores no declara al nuevo RAG apto para responder consultas todavía.
