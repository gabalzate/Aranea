# Auditar sin transferir el dictamen del investigador

Usa `revision = auditar(lote, model=modelo, usage=uso)` desde el servicio
autorizado con el [lote original](investigador.md) y el modelo fijado.
No hay publicación ni comprobación bibliográfica. No habilitar llamadas
de pago sin autorización. Usa un `RunUsage` propio por etapa para medir
también intentos fallidos; sin argumento se crea uno nuevo.

## Dos pasos independientes

1. **Partición:** solo se envía `afirmacion`. Se esperan de 1 a 20 `atomos`
   con `texto` literal y `autonoma`. No se separan las partes dependientes
   de un mismo mecanismo.
2. **Contraste:** por cada `atomo` se envían también `afirmacion` y todos los
   `pasajes` con [claves locales](protocolo-cientifico.md). Se piden solo
   `hallazgos`, cada uno con `id` exacto y su dictamen. Deben cubrir todos los
   documentos accesibles sin repetir claves, incluidos los contraejemplos.

Cada llamada abre una conversación sin herramientas, selecciones del investigador
ni historial. Se valida el ámbito antes y después. Una respuesta mal formada
permite una reparación de esa llamada, nunca por un juicio desfavorable, pérdida
de permiso o fallo de transporte. Si persiste el error o una entrada supera
160 000 caracteres se bloquea el lote con `PilotBlocked`.
Una partición que cambia el original, una referencia duplicada, desconocida o
incompleta y un `directo` incompatible con su propia aplicabilidad o con «no
consta» incumplen el formato exigido. En cambio, un dictamen válido, incluso
contrario a la afirmación, se conserva sin volver a preguntarlo.

Cada átomo vuelve a recibir el corpus. Una candidata con 20 partes requiere
21 llamadas sin incidencias y hasta 42 si se repara cada respuesta una vez.
No registres entradas, trazas de modelo, objetos ni respuestas. Para reanudar
reconstruye el lote, no guardes el corpus.

## Distinguir una transferencia de un dato ausente

Primero identifica el resultado observado sin usar la afirmación como evidencia. Si existe una relación pertinente que se está trasladando a otra matriz o condición, indica **qué resultado se traslada y qué cambia**: es `extrapolacion`. Si solo coincide el tema y falta una relación que se pueda transferir, es `insuficiente`. En cambio, demostrar una parte de la afirmación en la misma situación es `parcial`. El silencio no es una contradicción.

El esquema pide primero el pasaje y la evidencia (`alimento`, `tratamiento`, `resultado`, `limites`), luego el `motivo` y la `aplicabilidad`, y finalmente el `respaldo`. Los límites describen hasta dónde llega la observación. El orden orienta la generación, no impone una conclusión ni garantiza que el proveedor respete el orden.

La aplicabilidad se valora aparte. Si falta un dato necesario se conserva esa ausencia, sin inventarlo para justificar `directo`. El modelo recibe esta pauta antes de responder y la validación del servidor sigue rechazando un `directo` incompatible con sus propios campos. Ninguna etiqueta se corrige automáticamente por el tema del estudio.

## Leer el resultado

- Conserva juntos `revision.scope` y `revision.atomos`. Cada átomo incluye
  `candidata` (índice desde cero), `original`, `texto` literal y `hallazgos`.
  La partición debe reconstruir el original en orden, uniendo con un espacio.
- Cada hallazgo conserva `fuente` (identificador, versión, acceso, ubicación
  y pasaje originales), `respaldo`, `aplicabilidad`, `motivo`, `alimento`,
  `tratamiento`, `resultado` y `limites`. Puede haber varios pasajes distintos
  del mismo documento. Los metadatos se añaden como inaccesibles sin pasaje.
- Solo considera para redacción átomos con `elegible`: autónomos con respaldo
  directo aplicable, sin contradicción, extrapolación ni respaldo parcial.
  La insuficiencia no equivale a contradicción. Si se corta dentro de una
  oración se retiene toda esa candidata para revisión sin ofrecerla al redactor.

La cobertura literal no garantiza separación semántica, pertinencia del motivo
ni detección de todos los contraejemplos. Revisa los pasajes y límites antes
de aprobar. Las pruebas con respuestas simuladas y paráfrasis v1 comprueban
el contrato, no la precisión científica del modelo.
