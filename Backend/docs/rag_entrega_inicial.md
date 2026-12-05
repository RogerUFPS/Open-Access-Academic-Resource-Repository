# Fase intermedia: catálogo y RAG de entrega

Fecha: 2026-12-04. La etapa 7 sigue pendiente.

El responsable autorizó expresamente distribuir el catálogo y un lote RAG
inicial aprobados. Esta excepción corresponde solo al contenido versionado
de esta entrega. No cambia los permisos de proponer/aprobar del panel ni
convierte futuras cosechas, conversaciones o propuestas en ejemplos aprobados.
Preparar estos datos no reentrena los pesos del modelo generativo.

## Datos incluidos

- DOAJ y OpenAlex publicadas, conservando sus sintaxis y relaciones existentes.
- 1.647 revistas migradas con imagen temporal. Se publican 1.498 que cumplen
  las reglas actuales. Las otras 149 tienen su último enlace registrado como
  no disponible: no se falsean verificaciones ni se relajan validadores.
  El responsable confirmó mantener esas 149 revistas en borrador antes de
  comenzar la etapa 7; podrán revisarse posteriormente por el flujo habitual.
- 71 ejemplos RAG: 52 de aclaración vinculados a rutas reales
  programa → revista → plataforma y sus áreas, y 19 guías generales de
  aclaración, abstención y construcción conservadora de cadenas. Hay ejemplos
  tanto de consultas ambiguas como de consultas claras que deben continuar.
- Los ejemplos guían la conducta; sus temas y cadenas no prueban cobertura
  editorial. El Backend conserva la autoridad sobre las relaciones.

El conjunto original mantiene al menos 200 revistas asociadas por programa,
pero no todas son públicas mientras existan enlaces no disponibles. No debe
confundirse ese conteo total con cobertura pública efectiva.

## Arranque

El [Compose principal](../../docker-compose.yml) ejecuta en `backend-init`:

1. `migrate --noinput`: agrega una migración de publicación; conserva el
   historial de migraciones anteriores.
2. `install_delivery_assets`: instala en RustFS la copia distribuida de
   [temp.png](../apps/core/delivery_assets/temp.png), con clave reservada
   `delivery/v1/temp.png`. Comprueba SHA-256 para evitar subidas repetidas.
3. `prepare_delivery_rag`: importa el [corpus versionado](../apps/agent/delivery_data/catalog-v1.json),
   resuelve dependencias por nombres/ISSN, espera E5 e indexa las revisiones
   aprobadas. El modelo es el mismo multilingual-e5-small fijado en la etapa 5.
4. `bootstrap_superadmin`: mantiene el flujo existente de entrega del acceso
   inicial y su requisito de correo operativo.

La imagen fuente se incluye en la imagen Docker del backend desde
[delivery_assets/](../apps/core/delivery_assets/); no depende de un archivo en
la raíz del repositorio ni requiere una carga manual. El navegador muestra la
copia pública de RustFS. Los administradores pueden reemplazarla en cada
registro sin borrar la imagen compartida de los demás.

La API, los trabajadores y el planificador esperan al inicializador. La
configuración permanece en los `.env` de cada servicio. `RAG_BOOTSTRAP_TIMEOUT_SECONDS`
(900 s por defecto, en Backend) limita la espera inicial de E5. La primera
descarga necesita red; los pesos quedan en el volumen persistente.

Si falla la descarga, la imagen o la indexación, la inicialización falla con
un mensaje y se puede reintentar. No se anuncia como preparado un RAG sin
indexar. `--no-index` permite una importación manual sin E5, pero no prepara
la recuperación. Desactivar explícitamente `RAG_ENABLED` también omite índices.

## Preservación y cambios de servidor

- La publicación se limita a las claves del catálogo migrado y comprueba
  relaciones y verificaciones almacenadas, sin HTTP dentro de la migración.
  No restaura eliminados, plataformas obsoletas ni revistas con validación
  previa despublicadas. Conserva imágenes propias y sus miniaturas.
- El corpus no se genera desde nuevas entidades en cada arranque. Solo un
  borrador semilla intacto del lote puede recibir la autorización inicial.
  Ediciones, revisiones adicionales, aprobaciones humanas, suspensiones y
  retiros se conservan. Los registros que ya no resuelvan sus dependencias
  no reciben aprobación; el comando los informa para revisión.
- Las aprobaciones iniciales registran a Sistema y una razón que identifica
  la autorización de entrega. No se atribuyen a una persona que haya usado
  el panel ni se conceden permisos adicionales a Sistema.
- Cambiar entidades o relaciones mantiene la suspensión selectiva existente.
- Al restaurar en otro servidor se actualizan únicamente las URL del recurso
  temporal reservado según `S3_PUBLIC_ENDPOINT` y `S3_BUCKET`; las imágenes
  personalizadas se conservan. Reemplazar una imagen temporal no elimina el
  objeto compartido que todavía usan otras revistas.
- PostgreSQL administrado requiere pgvector disponible y habilitado. Los
  vectores se generan al desplegar; no se distribuyen IDs ni vectores ligados
  a otra base. El índice conserva la revisión del codificador y del contenido.

## Verificación

Se verificó una instalación aislada con PostgreSQL 18 + pgvector, RustFS y E5
reales, y una imagen Backend construida que contiene el PNG y el corpus sin
montar el código del host:

- APIs públicas de plataformas, revistas y snapshot: HTTP 200; snapshot con
  2 plataformas y 1.498 revistas.
- Imagen por HTTP anónimo: 200 y mismos bytes que el PNG distribuido.
- 71 revisiones aprobadas, dependencias válidas y 71 embeddings actuales.
- Recuperación real: bioplásticos en aclaración, solicitud de receta en
  abstención y humedales construidos en recomendación recuperan su ejemplo
  pertinente. Son comprobaciones funcionales, no una evaluación de calidad
  de todas las respuestas generadas.
- Segundo arranque: cero aprobaciones nuevas, cero subidas de imagen y
  revisiones/embeddings sin modificaciones.
- Herramientas reales del contenedor del agente, sin inferencia: lectura de
  los 52 programas, relaciones, sintaxis y títulos del nuevo snapshot. Para
  Ingeniería Biotecnológica se contabilizan 195 revistas públicas en DOAJ.
- 446 pruebas automatizadas aprobadas en PostgreSQL real (596,584 s de
  ejecución, además de la preparación inicial). Incluyen agente, plataformas,
  revistas, almacenamiento y selección migrada por programa.

Las pruebas automatizadas cubren preservación de revisión humana, propuestas
futuras pendientes, fallos del codificador, imagen compartida, restauración de
URL y conservación del catálogo durante la actualización.

Comando de la suite, ejecutado con configuración de pruebas en servicios aislados:

```bash
python manage.py test apps.agent apps.platforms apps.journal \
  apps.core.tests.test_storage apps.core.tests.test_delivery_assets \
  apps.harvesting.tests.test_program_journal_seed --noinput --keepdb -v 1
```

La verificación aislada no ejecutó el envío de correo de `bootstrap_superadmin`
ni nuevas inferencias generativas; ambos conservan el flujo previo. No se
modificó la base persistente del host durante estas pruebas.
