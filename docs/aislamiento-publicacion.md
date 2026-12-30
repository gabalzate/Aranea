# Las afirmaciones del piloto no pasan al circuito histórico

Publicar no habilita el uso de los datos editables. Para consultar las conclusiones aprobadas, usa la copia publicada del informe.

- La ficha para distribuidores de una revisión piloto no muestra afirmaciones. La comparación de versiones omite esa revisión para no contar borradores.
- Si el último diagnóstico publicado es piloto, la versión derivada no reutiliza conclusiones ni recupera un diagnóstico anterior. Se conservan las dependencias internas.
- `respaldar_aseveraciones` omite los pilotos, también con `--empresa`. No consulta sus fuentes ni los incluye en los totales.
- `enriquecer_ontologia` solo admite una cita local histórica verificada para productos con piloto. Sin ella se detiene antes de investigar o generar vectores. Con esa cita conserva el flujo habitual, que puede generar vectores de pago. Sin piloto se mantiene la búsqueda habitual.
