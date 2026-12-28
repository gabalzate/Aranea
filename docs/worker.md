# Trabajador de investigación

ARANEA usa **Procrastinate 3.12.0** sobre PostgreSQL. La cola comparte la base
`default` de Django y aprovecha `LISTEN/NOTIFY`; no necesita Redis.

Al solicitar un diagnóstico, la vista crea la ejecución en estado **Pendiente**
y encola `informes.tasks.ejecutar_diagnostico_task` en la misma transacción. La
petición devuelve de inmediato la página de estado. El trabajo permanece
pendiente hasta que un trabajador lo toma; después la ejecución muestra
**Ejecutando**, **Completada** o **Fallida**. El bloqueo de cola
`diagnosis:<ejecucion_id>` evita esperas duplicadas y el bloqueo de ejecución
impide que dos trabajos del mismo diagnóstico corran a la vez.

## Preparar la base

Instala las dependencias registradas y aplica todas las migraciones:

```sh
uv sync --locked
uv run python manage.py migrate
```

La aplicación `procrastinate.contrib.django` aporta sus propias migraciones
(hasta `0047` en esta versión). El `migrate` normal crea y actualiza sus tablas,
índices y funciones en PostgreSQL; no hace falta generar migraciones en ARANEA
ni ejecutar el comando SQL `schema` independiente.

## Ejecutar el trabajador

En local, desde la raíz del proyecto:

```sh
DJANGO_DEBUG=true uv run python manage.py procrastinate worker --queues research --concurrency 1
```

En producción se usa el mismo comando sin `DJANGO_DEBUG=true`, dentro de un
servicio independiente que tenga las mismas variables de entorno y acceso a la
base que la aplicación web:

```sh
python manage.py procrastinate worker --queues research --concurrency 1
```

Debe quedar siempre activo, bajo la supervisión de Compose/Coolify o del gestor
de procesos correspondiente. Las tareas son síncronas y hacen llamadas
bloqueantes de investigación: se inicia con concurrencia **1** y cualquier
aumento debe medirse antes de aplicarse. PostgreSQL notifica los trabajos
nuevos y el sondeo periódico de Procrastinate sirve como respaldo.

## Tareas disponibles

| Tarea | Argumento |
| --- | --- |
| `informes.tasks.ejecutar_diagnostico_task` | `ejecucion_id` |
| `informes.tasks.calcular_composicion_task` | `version_id` |
| `informes.tasks.generar_mejoras_task` | `version_id` |
| `informes.tasks.generar_atributos_task` | `version_id` |

Las tareas omiten ejecuciones activas o completadas para no duplicar resultados.
Los comandos de gestión existentes (`diagnosticar`, `componer`, `mejorar` y
`atributos`) siguen ejecutando sus pipelines directamente y no dependen del
trabajador.

## Fallos y reanudación

Cada pipeline guarda la ejecución como **Fallida** y conserva el detalle interno
para DatosCol. La tarea registra la excepción y la contiene para no derribar el
proceso trabajador. Los fallos dentro del pipeline no tienen reintentos
automáticos: así no se repiten llamadas externas de investigación. Los errores
anteriores al inicio del pipeline, por ejemplo al cargar sus identificadores,
tienen hasta tres reintentos de Procrastinate con 60 segundos de espera.

Una ejecución de diagnóstico fallida puede reanudarse con el mismo identificador;
el pipeline reutiliza los pasos ya guardados. Sustituye `123` por su ID:

```sh
python manage.py procrastinate defer \
  informes.tasks.ejecutar_diagnostico_task '{"ejecucion_id": 123}' \
  --lock diagnosis:123 --queueing-lock diagnosis:123 --ignore-already-enqueued
```

Antes de reanudar, DatosCol debe comprobar la causa del fallo. Para inspeccionar
la cola y el estado de los trabajos puede usarse:

```sh
python manage.py procrastinate shell
```
