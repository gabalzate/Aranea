# Registrar fuentes sin aprobar la afirmación

En `informes.fuentes`, usa `guardar_fuentes(aseveracion, fuentes, **contexto)`
una sola vez por afirmación durante la ejecución y antes de cualquier revisión.
Para consultar, incluso tras la publicación, usa `leer_fuentes(aseveracion, **contexto)`.
Ambas funciones devuelven una lista en orden de inserción. Una afirmación
anterior sin fuentes devuelve `[]`; no se convierte su cita en evidencia.

El contexto exige `empresa_id`, `ejecucion_id` y `version_id` enteros del
flujo autorizado, nunca de la fuente. Un contexto incoherente, datos inválidos
o un segundo registro provocan `ValidationError` sin guardar un conjunto parcial.
No uses el ORM directamente: las operaciones masivas omiten las validaciones.

## Datos de cada fuente

Entrega una lista no vacía de diccionarios con valores de texto.

| Campo | Regla |
| --- | --- |
| `identificador`, `version_fuente` | Par único por afirmación. Usa siempre la misma clave canónica (p. ej. `doi:10.1000/a`, normalizada a minúsculas) y la versión del documento, no del producto. |
| `acceso` | `metadatos` si no se accedió al contenido; `resumen` o `texto_completo` según lo consultado. |
| `ubicacion`, `pasaje` | Localización exacta y fragmento permitido obligatorios salvo para metadatos, donde ambos deben quedar vacíos. |
| `alimento`, `tratamiento`, `resultado`, `limites` | Contexto del estudio; omite lo desconocido. |
| `verificacion` | Identidad bibliográfica: `pending` por defecto, `verified` o `mismatch`. |

No envíes `respaldo` ni `aplicabilidad`. Ambos quedan en `sin_evaluar`,
aunque la cita esté verificada. Los metadatos no prueban la afirmación.
