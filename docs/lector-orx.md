# Leer un resumen con orx (piloto desactivado)

`OrxReader` no se activa al arrancar Django. Requiere un ejecutable POSIX de confianza instalado y controlado por administración. No acepte su ruta desde una petición. Antes de habilitarlo, verifique versión, permisos, destinos de red y política de telemetría del binario. No se ha confirmado un interruptor de telemetría ni probado un servicio real.

```python
from investigacion.orx import OrxReader

reader = OrxReader('/opt/openresearch/bin/orx')
reading = reader(result)  # AcademicResult de un índice de confianza
```

Entregue solo resultados públicos ya descubiertos, nunca entradas del usuario. La sintaxis no demuestra que un identificador sea público. El llamante debe comprobar posibles ecos de información privada antes del análisis. Un resumen no demuestra por sí mismo una afirmación.

| Identificador enviado | Fuente | Identidad exigida en la cabecera |
| --- | --- | --- |
| DOI simple, en minúsculas | `openalex` | `DOI: https://doi.org/<doi>` |
| PMID numérico si no hay DOI | `pubmed` | `PubMed: https://pubmed.ncbi.nlm.nih.gov/<id>/` |

Se ejecuta `orx paper <id> --source <fuente> --full` sin intérprete de comandos. No se envían consultas, títulos ni URL. Se excluyen arXiv por URL y DOI con rutas adicionales. Según el [código de referencia de OpenResearch](https://github.com/alphaXiv/OpenResearch/blob/66a48da91d428d7e5783250bc47db1414e75d4b0/crates/orx/src/commands/paper.rs), esas dos fuentes solo devuelven resúmenes. Incluso con `--full` o un enlace al PDF, el resultado es `('resumen', cuerpo)` sin recortar espacios ni saltos de línea.

Si falta el binario, falla el proceso, no coincide la identidad o no hay resumen válido, se devuelve `None`: no hay evidencia utilizable. No se registra la salida. Cada lectura usa directorio privado efímero, entorno mínimo sin credenciales heredadas, entrada cerrada y límites de 15 s de espera, 10 s de CPU, 1 GiB de espacio de direcciones y 1 MiB de salida. Estas medidas no aíslan un ejecutable hostil del sistema ni restringen por sí solas la red.
