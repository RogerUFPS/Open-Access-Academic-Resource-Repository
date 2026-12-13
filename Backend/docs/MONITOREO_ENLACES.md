# Monitoreo de enlaces

Las verificaciones revisan las URL generales de plataformas y las URL de revistas
asociadas a esas plataformas. Los endpoints de monitoreo encolan el trabajo y
responden `202`; el worker comprueba las URL y registra los resultados. El
programador solicita la comprobación general cada cuatro horas y revisa los
fallos pendientes cada quince minutos.

## Prioridades y deduplicación

La cola `harvesting` de RabbitMQ admite prioridades del 0 al 10. La cosecha y las
comprobaciones automáticas usan 1, las comprobaciones manuales masivas usan 5 y
las manuales específicas usan 9. La prioridad afecta los mensajes pendientes;
una comprobación en curso no se interrumpe.

La tabla `LinkCheckQueueItem` conserva la prioridad vigente de cada enlace.
Si se eleva la prioridad de un enlace pendiente, se publica otro mensaje
después de confirmar la transacción. El worker descarta mensajes antiguos cuya
prioridad ya no coincide. Consulta
[`link_queue.py`](../apps/platforms/link_queue.py) y
[`settings.py`](../config/settings.py) para las reglas y los horarios.

## Despliegue de la cola

El worker de Celery consume `harvesting`. Si RabbitMQ ya tiene una cola con ese
nombre declarada sin `x-max-priority=10`, no permite cambiar sus argumentos
en sitio y rechaza la declaración con `PRECONDITION_FAILED`.

Para migrar una instalación con esa cola, programa una ventana de mantenimiento.
Detén nuevas solicitudes de cosecha y monitoreo y pausa `beat`; deja que el worker
anterior termine el trabajo. Comprueba en RabbitMQ que no queden mensajes listos
ni sin confirmar en `harvesting`, y en el panel que no queden ejecuciones activas.
Con los productores y el worker anterior detenidos, elimina únicamente la cola
vacía `harvesting` y arranca los servicios actualizados. Verifica que RabbitMQ
declare de nuevo la cola con `x-max-priority=10` y que una verificación manual
termine antes de reactivar la programación. Las colas del agente y el volumen de
RabbitMQ no requieren cambios.
