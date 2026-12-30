# Investigar una operación sin aprobar conclusiones

La API es síncrona y no está activada en producción. Solo para diagnósticos autorizados: construye el [ámbito privado](privacidad-piloto.md) en el servidor e inyecta los clientes académicos y el modelo fijado por el servicio. No aceptes estos objetos desde una petición.

```python
from informes.auditor import auditar
from informes.investigador import investigar
from pydantic_ai.usage import RunUsage

uso = RunUsage()
lote = investigar(scope, clients=clientes, model=modelo, reader=lector, usage=uso)
revision = auditar(lote, model=modelo, usage=RunUsage())
```

- Pasa el lote en memoria al [auditor](auditor.md). Incluye todos los fragmentos autorizados, no solo los seleccionados. No serialices ni registres el lote.
- `lote.scope` identifica empresa, versión, ejecución y operación. No enviarlo al modelo. `lote.usage` conserva los contadores sin calcular costes. El argumento opcional `usage` permite recoger también el consumo registrado antes de un fallo; usa una instancia nueva por intento.
- `reader` es opcional. Recibe un `AcademicResult` por documento, sin URL de proveedor, y devuelve `('texto_completo', cuerpo)`, `('resumen', cuerpo)` o `None`. Solo conectar lectores de confianza que permitan procesar el cuerpo y conservar extractos. El texto completo tiene prioridad sobre el resumen indexado. Los metadatos sin texto quedan aparte en `lote.metadatos`; por sí solos no generan candidatas.
- La deduplicación une DOI y PMID observados, no infiere independencia experimental. El modelo compara los documentos como datos no fiables, sin herramientas de búsqueda. Debe seleccionar un fragmento por documento y candidata, incluso para resultados nulos, contrarios o de otro contexto. La selección no prueba relevancia ni respaldo. El auditor debe comprobar ambos y extraer el contexto del estudio.
- `candidata.fuentes` es una lista de diccionarios para [guardar_fuentes](fuentes-cientificas.md), sin verificación bibliográfica ni aprobación. La ubicación `resumen[2:19]` indica caracteres del original desde cero, fin exclusivo. Cada pasaje tiene hasta 400 caracteres. La versión registra fecha de la ficha, acceso y huella SHA-256 del cuerpo consultado, no una edición editorial.

## Selección y recuperación

El modelo recibe `documentos` como un mapa de [identificadores locales](protocolo-cientifico.md) a pasajes. Por ejemplo, `{"texto":"La absorción aumentó.", "fragmentos":["D2F1","D1F2"]}` selecciona el segundo pasaje del primer documento y el primero del segundo. El servidor devuelve las fuentes en orden del corpus, no del modelo.

El investigador debe proponer mecanismos o cambios del alimento durante la elaboración, no efectos fisiológicos que solo comparten vocabulario con la operación. Se pide una relación por candidata. Es una instrucción al modelo, no un filtro automático: los documentos se conservan para contraste, incluidos los resultados nulos y contrarios.

El investigador recibe las reglas de texto antes de generar candidatas: español, hasta 600 caracteres, sin citas ni identificadores en la frase. Debe expresar comparadores y unidades con palabras cuando el símbolo no esté permitido, conservando el sentido y la certeza. El servidor no elimina caracteres para aceptar una frase: quitar `>` de una comparación, por ejemplo, cambiaría su significado.

Si faltan identificadores, sobran, no existen o se repite un documento, primero se validan los textos de **todas** las candidatas. Después se piden solo los identificadores una vez por selección inválida, con el texto validado y la misma evidencia. La reparación pide un objeto como `{"D1":"D1F2","D2":"D2F1"}`. Cada campo es obligatorio y solo admite identificadores del documento correspondiente. No se completan huecos ni se repiten búsquedas o lecturas.

Si no se obtiene una respuesta estructurada, se permite una reparación de formato. Si ya hay una lista de candidatas, no se vuelve a generar para corregir campos adicionales, más de 12 candidatas, textos inválidos o estructuras no admitidas. En `fragmentos`, una lista ausente o nula y los índices enteros antiguos permiten pedir identificadores; un diccionario, valores booleanos o decimales no. Estas estructuras no admitidas, un fallo de privacidad o de transporte o una reparación fallida bloquean el lote completo.

Ante `PilotBlocked` no registres entradas ni reconstruyas consultas libres. Reintentar la operación reutiliza solo búsquedas válidas del mismo ámbito. Lectura, síntesis y validación se repiten. Si el JSON supera 160 000 caracteres se bloquea antes de inferir, sin omitir documentos silenciosamente. La autorización de pago, los límites del modelo, la auditoría y la persistencia corresponden al servicio integrador.
