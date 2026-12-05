# Administración de ejemplos del agente

Etapa 4 del [plan](../../Agent/docs/plan_mejoras_agente.md). Integra los servicios
de revisión existentes con la API y el panel. La recuperación vectorial se
incorpora posteriormente en la [etapa 5](rag_etapa_5.md).

## Panel

La ruta `/admin/ejemplos-agente`, accesible desde «Ejemplos del agente» en el
menú del panel, permite:

- Buscar mensajes y filtrar por borrador, aprobado, pendiente de revisión o retirado.
- Consultar las versiones, la aprobación vigente y el historial con autor, fecha y motivo.
- Crear propuestas y correcciones sin sobrescribir versiones anteriores.
- Elegir dependencias por nombre, con búsqueda y paginación del catálogo.
- Revisar problemas de publicación, referencias ausentes y huellas desactualizadas.
- Aprobar una versión concreta, confirmar vigencia, suspender o retirar con los permisos correspondientes.

La lista permanece como punto de entrada. «Nuevo ejemplo» y «Ver ejemplo» abren
ventanas emergentes; el detalle se organiza en las pestañas Contenido,
Dependencias y Revisión. La versión vigente y la versión consultada se distinguen
en la cabecera. El historial se abre desde el detalle en otra ventana, sin perder
el ejemplo que se estaba consultando.

Las dependencias se agrupan por tipo y admiten búsqueda local. Cada referencia
se muestra en una tarjeta redondeada: azul para clasificación académica, ámbar
para revistas/editoriales, verde para plataformas/sintaxis, violeta para
relaciones y gris para otros datos. El texto identifica siempre el tipo; el
color no indica aprobación ni sustituye los avisos de referencias ausentes.
Las ayudas «?» explican el significado de los campos, su propósito y sus límites
dentro del sistema, reutilizando el componente de ayuda del panel.

La edición usa campos de mensaje, contexto, respuesta esperada y guía; no exige
escribir JSON ni identificadores del catálogo. Cuando contexto y respuesta no
cambian, se conserva su estructura original. Al editar su texto, se guarda una
descripción de contexto o un mensaje de respuesta respectivamente. Las
dependencias relacionadas se capturan nuevamente para cada propuesta.

Solo se muestran acciones concedidas al usuario; el Backend vuelve a comprobar
los permisos. El menú sigue el patrón del panel existente: la ruta muestra una
explicación de acceso denegado si el usuario no tiene permiso de lectura.

## Permisos

| Permiso | Operaciones |
| --- | --- |
| `agent.rag-examples.view` | Listar, consultar versiones, historial y opciones del catálogo. |
| `agent.rag-examples.propose` | Crear ejemplos y proponer nuevas versiones. |
| `agent.rag-examples.approve` | Aprobar, confirmar vigencia, suspender y retirar. |

La matriz de usuarios/presets muestra etiquetas en español para estos permisos.
Un proponente no puede aprobar ni confirmar por utilizar otra URL. El autor o
aprobador se toma de la sesión; el cliente no puede establecer autoría, estado,
vectores ni metadatos de aprobación.

## API

Los endpoints se registran en [urls.py](../apps/agent/urls.py), con
[serializadores estrictos](../apps/agent/rag_serializers.py) y
[vistas administrativas](../apps/agent/rag_views.py).

| Ruta bajo `/api/agent/rag-examples/` | Método | Resultado |
| --- | --- | --- |
| raíz | GET | Listado paginado; filtros `status`, `search`, `page`, `page_size`. |
| raíz | POST | Propuesta inicial con clave generada por el servidor. |
| `<uuid>/` | GET | Metadatos y versiones más reciente/aprobada vigente. |
| `<uuid>/revisions/` | GET | Versiones completas paginadas. |
| `<uuid>/revisions/` | POST | Nueva propuesta; requiere `expected_latest_revision`. |
| `<uuid>/history/` | GET | Eventos paginados con autor, fecha, versión y motivo. |
| `<uuid>/approve/` | POST | Aprobar la revisión indicada. |
| `<uuid>/confirm/` | POST | Confirmación humana con otra revisión y dependencias recapturadas. |
| `<uuid>/suspend/` | POST | Suspensión explícita sin borrar versiones. |
| `<uuid>/retire/` | POST | Retirada sin eliminación física. |
| `dependency-options/` | GET | Opciones paginadas por `kind` y búsqueda por nombres/ISSN. |

Las respuestas no incluyen vectores ni credenciales y llevan caché privada con
`no-store`. No se habilitan actualizaciones directas ni eliminación de versiones.
Las operaciones del Frontend pasan por la lista explícita de Server Actions,
con sesión y verificación CSRF existentes.

Las propuestas aceptan los campos de contenido y hasta 100 referencias
declaradas. Los extremos derivados se incorporan en el servicio de dominio.
Los ejemplos generales no admiten dependencias; los editoriales deben declarar
al menos una. La aprobación comprueba nuevamente la vigencia del catálogo.

## Concurrencia

Toda decisión incluye `revision_id`, `expected_latest_revision`,
`expected_active_revision` y `expected_status`. El Backend bloquea el ejemplo,
contrasta lo que vio el revisor con su estado actual y devuelve HTTP 409 si
cambió. No se repite una decisión automáticamente. El editor conserva la versión
de referencia con la que se abrió, aunque se actualice la caché.

Suspender, retirar o confirmar requiere indicar un motivo y revisar la versión
vigente del ejemplo (o la última si nunca se aprobó). Aprobar conserva la nota
opcional del revisor. Las decisiones mantienen las restricciones transaccionales
de la etapa anterior y las comprobaciones sobre dependencias publicadas.

## Implementación y verificación

- Panel: [RagExamplesPanel.jsx](../../Frontend/src/features/admin/agent/components/RagExamplesPanel.jsx).
- Edición y dependencias: [RagExampleEditor.jsx](../../Frontend/src/features/admin/agent/components/RagExampleEditor.jsx).
- Contratos del cliente: [ragAdminService.js](../../Frontend/src/features/admin/agent/ragAdminService.js).
- Pruebas de API: [test_rag_admin.py](../apps/agent/tests/test_rag_admin.py).
- Pruebas del cliente/Server Actions: [rag-admin.test.mjs](../../Frontend/tests/rag-admin.test.mjs).

Resultados del 2026-12-04:

| Comprobación | Resultado |
| --- | --- |
| Suite completa `apps.agent apps.account.tests`, PostgreSQL 18 con pgvector y base creada desde cero | 115 pruebas correctas; 63,157 s de ejecución, además de las migraciones iniciales. |
| API administrativa sobre PostgreSQL 18 con pgvector | 14 pruebas correctas: permisos, autoría, aprobación, versiones, dependencias, conflictos e historial. |
| Cliente y Server Actions, incluyendo regresiones de chat, modelos y seguridad de cuentas | 23 pruebas correctas; cinco pertenecen al nuevo módulo. |
| ESLint del módulo y componentes compartidos modificados | Sin errores. |
| Compilación de producción de Next.js | Correcta; incluye `/admin/ejemplos-agente`. |
| Chromium automatizado, con sesión y API reales en una red temporal | Creación, aprobación, corrección conservando la aprobación anterior, suspensión, confirmación, retirada y selección del catálogo correctas. |
| Vista móvil de 390 px y errores de JavaScript | Sin desbordamiento horizontal ni errores de página en el flujo comprobado. |
| `makemigrations --check --dry-run` | Sin cambios de esquema pendientes. |
| Diagnósticos del editor, enlaces locales y `git diff --check` | Sin errores. |

La prueba de navegador usa datos sintéticos y pasa por las Server Actions con
sesión y CSRF reales. Las pruebas de permisos de la API comprueban además que
un lector o proponente no puede tomar decisiones por acceder directamente a una URL.
Los recuentos de ejecuciones focalizadas y completas se solapan y no se suman.
La revisión visual posterior de esta etapa pasó siete pruebas focalizadas del
cliente/Server Actions, ESLint y una nueva compilación de producción. En Chromium
con API y sesión temporales se comprobaron las ventanas de creación/detalle,
el historial anidado, ayudas, pestañas, creación/aprobación/corrección, conservación
de la aprobación anterior, tarjetas y búsqueda de dependencias, selección y
retirada de referencias, cierre con Escape y retorno del foco. Se revisaron
capturas de escritorio y de móvil de 390 px, sin errores de JavaScript ni
desbordamiento horizontal. Esta revisión modifica solo la presentación del
Frontend; conserva los contratos y permisos de la API ya verificados.
Las pruebas utilizan servicios y cuentas temporales; no modifican la base activa.
Esta etapa no requiere otra migración de esquema, pero el despliegue debe contar
con las migraciones y las imágenes de las etapas 2 y 3.

La retirada del recuperador SQLite FTS5 y su sustitución se documentan en la
[etapa 5](rag_etapa_5.md).
