# Diagnóstico científico: desactivado por defecto

No activar ni ejecutar ensayos de pago sin autorización separada. La simulación no acredita calidad, coste real ni permiso para desplegar. El piloto termina en **revisión humana**, nunca publica.

## Selección y vuelta atrás

- Solo tras superar los criterios y recibir autorización, configurar internamente en Django `PILOTO_DIAGNOSTICOS` como colección de pares exactos de enteros `((empresa_id, version_id),)`. Omitir el ajuste equivale a `()`. No hay comodines, variable de entorno, opción de consola ni control web. Coordinar la configuración de todos los procesos que crean diagnósticos.
- Solo al crear una ejecución nueva, `solicitar_diagnostico` congela la versión y guarda juntos la ejecución, el modelo vigente y, si coincide el par, la marca `Piloto`. Si falta el modelo del piloto, se revierte la solicitud sin encolar ni recurrir al motor anterior. Una solicitud existente no cambia de motor. La web, el trabajador y `diagnosticar` respetan la marca persistida.
- Para revertir, retirar los pares o volver a `()` y recargar los procesos. Esto afecta **solo a nuevas ejecuciones**. No cancela trabajos pendientes ni cambia el modelo, las revisiones o la evidencia anteriores. Para detener gastos pendientes, detener el despacho antes de revertir y revisar la cola.
- Un fallo no deriva al motor anterior. Los trabajos automáticos del piloto llevan `solo_pendiente=True`; no repetirán un intento fallido. Antes de [reanudar explícitamente por ID](worker.md#fallos-y-reanudación), autorizar el posible gasto adicional. Se omiten las operaciones cerradas, aun vacías; las etapas no cerradas pueden repetir llamadas. Solicitar otro diagnóstico después de un fallo crea una **nueva ejecución**, no reanuda la anterior.

## Experimento con auditor independiente

La [sombra dual](sombra-dual.md) es una ruta separada para datos sintéticos. No cambia el diagnóstico persistente ni la sombra de un solo modelo.

## Simulación interna sin publicar

Usar únicamente un diagnóstico de prueba aislado, congelado, en ejecución, con intento positivo y modelo fijado. No compartir el ID con una ejecución que vaya a utilizar resultados reales: la única escritura es la caché privada `PilotSearch` de T3, reutilizable dentro de ese ámbito. No modificar históricos para preparar la prueba.

`informes.motor_piloto.sombra(ejecucion, proveedores=fabrica)` exige una fábrica interna de confianza que reciba el nombre fijado y devuelva `(modelo, ResearchClients)`. Usar dobles sin red. Nunca aceptar proveedores, direcciones ni credenciales de una petición. No hay proveedor predeterminado en sombra. El motor persistente acepta la misma fábrica mediante `ejecutar_diagnostico(..., proveedores_piloto=fabrica)`; sin inyección usa NaN e índices configurados y puede consumir créditos. Ninguno habilita orx.

La sombra devuelve `(resultados, detalles)` en memoria: por operación, auditoría, fichas y contadores originales (`uso_investigador`, `auditoria.usage`); por etapa, [medición](medicion-piloto.md). No registrar el contenido. No crea afirmaciones, decisiones, publicaciones, telemetría ni trabajos, y no cambia el estado del diagnóstico.
