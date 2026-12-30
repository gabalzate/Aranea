# Registro de una operación del piloto

El registro **no activa el piloto ni publica**. Solo una ejecución nueva con modelo fijado y marca `Piloto` explícita podrá recibir resultados. No crear la marca en comparaciones en sombra ni deducirla del modelo, de las búsquedas o de informes anteriores. La migración 0008 solo crea tablas.

## Cerrar una operación

1. El servicio autorizado obtiene la empresa del contexto de confianza y pasa la salida interna de `auditar` a `registrar_operacion(auditoria, empresa_id=empresa.pk)`. No aceptar auditorías reconstruidas de una petición.
2. La transacción bloquea la marca y los padres, comprueba el alcance y exige un diagnóstico en ejecución sin revisiones. Inserta aseveraciones como hipótesis, dependencias y fuentes. Cualquier fallo revierte el lote y devuelve `PilotBlocked`.
3. `piloto.operaciones` contiene un cierre por operación terminada, incluso sin resultados (`atomos=[]`). Repetir el mismo resultado en esa etapa devuelve el cierre; uno distinto falla. Los consumos no forman parte de la comparación.

`atomos` conserva la lista ordenada de átomos de T5 con todos sus hallazgos, `aseveracion_id` y `propuesta` literal de T6 o `null`. No guarda conversaciones ni corpus. La primera observación por identificador y versión representa la edición en `FuenteAseveracion`; consultar la ficha para ver también los demás pasajes, límites y objeciones. Los metadatos no respaldan una conclusión.

## Contrato para revisión

Bajo el mismo bloqueo de `Piloto`, la siguiente etapa debe comprobar la totalidad de los cierres y su alcance. Cada decisión se agrega a `revision.dictamenes`; la vigente por aseveración es la última por clave primaria. Editar requiere agregar un estado `pendiente` con el texto nuevo. Una propuesta no equivale a aprobación.

Reservar `revision.publicacion` para la copia estable. Numerar desde uno sin saltos dentro del piloto; corregir en otra revisión. La unicidad se impone en la base; el orden y la autorización corresponden al servicio. Los registros rechazan cambios y borrados por instancia, no por SQL ni operaciones masivas del ORM.
