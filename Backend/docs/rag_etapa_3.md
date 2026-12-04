# RAG supervisado: semillas y cambios del catálogo

Etapa 3 del [plan](../../Agent/docs/plan_mejoras_agente.md). Continúa el esquema
de la [etapa 2](rag_etapa_2.md), sin conectar aún la recuperación al agente.

## Carga inicial

El comando [seed_rag_examples](../apps/agent/management/commands/seed_rag_examples.py)
ejecuta la carga de [rag_seeds.py](../apps/agent/rag_seeds.py). El
[Compose principal](../../docker-compose.yml) lo llama desde `backend-init`,
después de las migraciones y antes del bootstrap del administrador.

```bash
python manage.py migrate --noinput
python manage.py seed_rag_examples
```

Esquema, semillas y cálculo de embeddings siguen siendo pasos diferentes. No
se descarga E5 ni se calculan vectores al migrar o cargar borradores.

La carga incluye:

- Tres guías generales sobre aclaración, alcance del asistente y conservación
  del término original ante equivalencias dudosas.
- Un borrador de aclaración por programa que tenga una ruta real
  programa → revista → plataforma. Se conservan como dependencias esa ruta,
  las relaciones programa/área existentes y sus entidades, incluida la sintaxis.

Las revistas y plataformas pueden estar sin publicar al crear el borrador; no
pueden sustentar su aprobación hasta que cumplan las condiciones del catálogo.
Los borradores generales pueden aprobarse independientemente.

La selección por programa pide un tema o propósito cuando solo se ha indicado
el destinatario. No inventa un tema científico, no traduce títulos ni introduce
conocimiento editorial. No se rellenan cientos de ejemplos casi idénticos para
alcanzar una cuota: esta carga es un punto de partida para revisión y curación,
no un RAG ya aprobado ni una evaluación de su calidad futura.

Cada ejemplo tiene una clave estable; el origen de semilla queda separado del
contenido humano. Una clave existente se conserva sin modificaciones. Los
programas ya asociados a una semilla se reconocen también por sus dependencias,
evitando crear sustitutos cuando se renombra el programa o cambia su ruta.
Se preservan ediciones, versiones, aprobaciones, suspensiones y retiradas.
Cada creación es transaccional; una ejecución interrumpida puede repetirse.

Las claves de entidades y relaciones se calculan con nombres/identificadores
naturales y extremos de relaciones, sin incluir el ID numérico local. Una copia
completa de PostgreSQL conserva datos y claves. Una importación parcial que
cambie IDs necesita resolver sus dependencias: si un destino falta o su huella
no coincide, queda pendiente y no puede aprobarse. No se enlaza automáticamente
un ID de otra base a una entidad por coincidencia numérica.

## Dependencias y vigencia

[rag_dependencies.py](../apps/agent/rag_dependencies.py) captura las dependencias
concretas, amplía los extremos de relaciones y guarda una huella de los campos
relevantes. Así, declarar una relación revista/programa también registra la
revista y el programa. Una plataforma incorpora su sintaxis y una revista su
editorial cuando exista.

Se distinguen contenido y publicación: publicar una revista puede habilitar la
aprobación de un borrador; no exige reescribirlo si su contenido sigue igual.
Renombrar entidades, cambiar títulos, fechas de origen, editorial, extremos de
relaciones, sintaxis o cobertura declarada sí afecta sus huellas. Los cambios
de auditoría y las escrituras con valores idénticos se ignoran.

Las dependencias son concretas: no autorizan convertir un ejemplo en una fuente
de conteos globales, ausencia de cobertura o relaciones editoriales adicionales.
Esas respuestas siguen dependiendo del catálogo actual del Backend. Añadir una
relación diferente no invalida por sí solo una ruta concreta que continúa válida.

La comprobación `dependency_issues` carga dependencias y catálogo por lotes,
sin HTTP ni una consulta por ejemplo. Queda preparada como guarda de vigencia
para la futura recuperación. Todavía no selecciona ejemplos ni permite saltarse
la aprobación, el estado activo o la vigencia de embeddings.

## Suspensión inmediata

La migración [0006_rag_catalog_invalidation](../apps/agent/migrations/0006_rag_catalog_invalidation.py)
instala triggers PostgreSQL sobre los 17 tipos de entidades/relaciones admitidos.
Cubren `UPDATE` y `DELETE`, incluidos cambios por ORM, actualizaciones masivas
y SQL directo, dentro de la transacción que modifica el catálogo.

Cuando un campo relevante cambia:

1. Se buscan ejemplos aprobados cuya revisión activa dependa del registro.
2. Solo esos ejemplos pasan a suspendidos/pendientes de revisión.
3. Se registra fecha, motivo y destino afectado como evento automático, sin
   atribuirlo a una persona ni alterar revisiones, contenido o vectores.

Una reversión de la operación de catálogo revierte también la suspensión y su
evento. Restaurar o volver a publicar una entidad no reactiva ejemplos. Un
borrador ya está pendiente; si cambia su contenido de catálogo, la guarda
impide aprobar sus huellas antiguas. Una propuesta pendiente tampoco suspende
una revisión activa independiente que continúe válida.

Los triggers no sustituyen la comprobación final de vigencia. No cubren
`TRUNCATE`, desactivación administrativa de triggers ni importaciones con
protecciones deshabilitadas; esas operaciones requieren revisar el estado antes
de habilitar recuperación. La extensión y la invalidación se verifican con
PostgreSQL real; SQLite solo se utiliza para pruebas de reglas y semillas.

## Revisión humana

[review_example](../apps/agent/rag_services.py) exige el permiso de aprobación y
un motivo para confirmar, suspender o retirar. Confirmar crea otra revisión con
el mismo contenido y dependencias recapturadas del catálogo vigente, y registra
la nueva aprobación y la confirmación humana. Nunca cambia las huellas de la
revisión histórica. Una dependencia ausente o sin publicar impide confirmar;
la operación fallida no deja una versión parcial.

Para corregir contenido o dependencias se propone una revisión nueva y se
aprueba mediante los servicios existentes. Un ejemplo retirado no se confirma
directamente: requiere una propuesta y aprobación explícitas.

La migración [0005_rag_dependency_snapshots](../apps/agent/migrations/0005_rag_dependency_snapshots.py)
admite referencias aún no resueltas y añade las huellas y motivos de revisión.
La siguiente migración suspende aprobaciones editoriales anteriores a este
seguimiento, preservando su historial y vectores. No se presupone que esas
aprobaciones antiguas demuestren la vigencia actual del catálogo.

## Pruebas y límites

[test_rag_lifecycle.py](../apps/agent/tests/test_rag_lifecycle.py) verifica carga
repetida, preservación del trabajo humano, claves sin IDs locales, dependencias
ausentes, confirmación, invalidación selectiva, SQL directo y rollback.
[test_rag_migrations.py](../apps/agent/tests/test_rag_migrations.py) comprueba
migraciones sobre versiones anteriores, incluidos datos RAG aprobados y vectores.

En un despliegue limpio y aislado con las semillas actuales del catálogo, la
primera carga creó **55 borradores**: 52 dependientes del catálogo y tres
generales. La segunda creó cero y conservó los 55. Ninguno quedó aprobado ni
activo. Los 52 editoriales quedaron pendientes de publicación/revisión.

La prueba de guarda comparó una revisión con 100 revisiones: ambas necesitaron
la misma cantidad de consultas SQL (como máximo cinco en esa fixture), sin
llamadas al Backend por HTTP.
Los tiempos de las suites no representan latencia del modelo ni del RAG vectorial.

Resultados del 2026-12-04:

| Comprobación | Resultado |
| --- | --- |
| Suite completa `apps.agent apps.account.tests`, PostgreSQL 18 con pgvector, base creada desde cero | 100 pruebas correctas; 56,149 s de ejecución, además de la carga inicial de migraciones. |
| Comprobación adicional de la guarda de migración repetida sobre una aprobación con huellas | Correcta, en transacción revertida; no suspendió una aprobación vigente. |
| Ejecución focalizada anterior de reglas y semillas sobre SQLite | 34 pruebas, 25 correctas y nueve omitidas porque requieren triggers PostgreSQL; 2,189 s. |
| Inicialización limpia y repetición de semillas | 55 creados; cero adicionales en la segunda carga; todos pendientes. |
| `makemigrations --check --dry-run`, diagnósticos del editor, enlaces locales, `docker compose config --quiet` y `git diff --check` | Sin errores. |

Las suites se solapan; sus recuentos no deben sumarse como pruebas distintas.
Las bases utilizadas son temporales, en una red Docker interna y sin puertos
publicados; no se migró ni modificó la base activa. No se ha implementado el
panel administrativo ni la recuperación vectorial.

## Retirada de SQLite FTS5

Se conserva el recuperador actual mientras el agente lo utilice. Cuando la
etapa 5 sustituya esa recuperación y valide su funcionamiento, se deben retirar
el código FTS5, su indexación, variables exclusivas, recursos y pruebas sin
consumidores. Debe comprobarse también la documentación y el almacenamiento
persistente asociado, sin borrar otros datos del servicio. Esta limpieza no
incluye SQLite como motor de pruebas del Backend.

El comportamiento transaccional de los triggers sigue la
[documentación de PostgreSQL 18](https://www.postgresql.org/docs/18/trigger-definition.html).
