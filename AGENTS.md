
# Project Context

## 1. Descripción del proyecto

El proyecto Repositorio y agente orientador de bases de datos de acceso abierto, responde a una dificultad de la comunidad académica: existe una amplia oferta de recursos de acceso abierto, pero se encuentra dispersa y no hay un mapa que indique dónde buscar según cada necesidad. La orientación que hoy brinda el personal bibliotecario se resuelve caso por caso, no queda registrada en ningún sistema y se pierde cuando el personal rota.

Su objetivo es registrar, clasificar y mantener actualizado un repositorio de bases de datos y revistas académicas de acceso abierto, e incorporar un agente conversacional que, a partir de una necesidad de información expresada en lenguaje natural, recomiende las fuentes pertinentes y una estrategia de búsqueda concreta para cada una.


## 2. Tecnologías

El proyecto utiliza las siguientes tecnologías:

- Backend: Django
- Frontend: React
- Base de datos: PostgreSQL
- Infraestructura: Docker y Docker Compose

No asumas tecnologías que no estén confirmadas en el código.

## 3. Organización del repositorio

Backend/: Código fuente del Backend
Frontend/: Código fuente del Frontend .
Agent/: Codigo fuente del Agente.
AuditCompressor/: Codigo fuente del servicio de compresión de auditoría.
Postgres/: Codigo fuente de requerimiento para servicio de base de datos local.
RabbitMQ/: Codigo fuente de requerimiento para servicio de broker local.
RustFS/: Codigo fuente de requerimiento para servicio de S3 local.

Esta estructura es ilustrativa y debe adaptarse
a la estructura real del repositorio.

## 4. Ejecución del proyecto

Unicamente usa Docker para poder ejecutar el proyecto, evita usar Python, npm, o cualquier otro medio. Docker debe prevalecer ante todo. 

Si quieres ejecutar algún script, usa docker.

## 5. Convenciones generales

- Mantener la organización modular existente.
- Respetar las responsabilidades de cada capa.
- Utilizar las convenciones de nombres existentes.
- Evitar duplicación de responsabilidades.
- No asumir comportamientos sin evidencia en el código.
- No modificar código generado directamente.

## 6. Seguridad y alcance

- No divulgar valores de variables de entorno,
  credenciales ni secretos.
- No modificar archivos ajenos al objetivo solicitado.
- No acceder a archivos externos al proyecto.
- No utilizar subagentes salvo solicitud explícita
  del usuario.

