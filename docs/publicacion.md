# Publicar una revisión del piloto

El cliente debe recibir solo `PublicacionPiloto.snapshot` de la revisión publicada y autorizada para su empresa: una lista de propuestas literales en texto plano. Mostrar con escape HTML, sin sumar aseveraciones vivas, pasajes, motivos ni fichas internas. Una corrección abierta no reemplaza la copia anterior.

## Flujo interno (`informes.publicacion`)

Solo para un superusuario activo de la plataforma, incluso entre empresas. Usar `request.user` y el identificador de revisión de la ruta. Un rechazo lanza `PilotBlocked`: recargar antes de repetir una acción. No recuperar los datos por la ruta histórica en caso de error.

1. `leer(usuario, revision_id)` devuelve `filas` y `version` del conjunto actual. Se puede consultar en cola o en revisión. Iniciar la revisión antes de decidir.
2. Por cada fila, contrastar `texto` con `texto_auditado`, los `hallazgos` y la `propuesta`. Enviar `decidir(usuario, revision_id, aseveracion_id, version, estado, motivo, bibliografica=True, cientifica=True)` con la versión de **esa fila**. Usar `aprobada` solo si se verificaron explícitamente ambas dimensiones, o `excluida` con motivo, sin necesitar esas confirmaciones.
3. `editar(usuario, revision_id, aseveracion_id, version, texto, motivo)` registra el cambio y deja pendiente esa fila. Un texto diferente solo puede excluirse; para aprobarlo se necesita otra auditoría o restaurar literalmente el texto admitido y volver a validarlo.
4. `publicar(usuario, revision_id, version)` requiere la versión del **conjunto**, todas las decisiones y al menos una aprobación vigente. Devuelve la publicación numerada. `corregir(usuario, revision_id)` sobre la última publicada devuelve otra revisión de la misma ejecución, ya en revisión y sin decisiones heredadas.

## Límites

La aprobación humana queda en el dictamen, no cambia la certeza ni convierte `pending` en `verified` en la verificación automática. Se exige evidencia directa aplicable y la propuesta canónica de T6. Las operaciones sin resultados también deben estar cerradas. Los bloqueos y validaciones protegen el flujo de aplicación, no escrituras masivas, SQL directo ni administradores de base de datos. El servicio no activa el piloto ni modifica publicaciones históricas.
