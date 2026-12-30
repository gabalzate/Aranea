# Referencia científica v1

**Clave v1 aprobada para comparación de pruebas** (A–I). Esta aprobación no certifica informes de clientes.
Las pruebas de integridad no sustituyen la revisión científica.

## Cómo revisar

1. Leer [las entradas](../investigacion/tests/referencia/inputs-v1.json) sin consultar la clave. Para cada afirmación, anotar qué parte respalda la observación y hasta dónde se aplica.
2. Contrastar esas notas con [la clave](../investigacion/tests/referencia/key-v1.json). Revisar tanto el dictamen como el motivo. Un DOI correcto identifica el estudio, no valida la afirmación.
3. Resolver diferencias y registrar la aprobación humana de la versión exacta antes de comparar. Mantener juntos los dos archivos de cada versión; si cambia el contenido, crear otra versión y revisarla de nuevo.

## Qué recibe el sistema

Solo la entrada correspondiente, sin la clave ni esta guía. No consultar enlaces ni completar los datos con búsquedas. Las letras sirven para relacionar entradas y dictámenes fuera del sistema.

- **A–G:** reformulaciones desidentificadas y síntesis en español de las notas públicas de auditoría, no citas textuales ni copias del informe. `location` indica el alcance disponible. En C y E solo consta el resumen indexado. En E, el [resumen del ensayo](https://europepmc.org/article/MED/9209178) documenta la dirección del efecto, el perfil de isómeros y el aceite utilizado en ambas preparaciones.
- **H–I:** controles independientes inventados, sin DOI real. H aporta una medición opuesta. I conserva únicamente un identificador de fuente: los campos nulos representan falta de acceso, no un resultado negativo.

La clave evalúa cada afirmación completa. El respaldo parcial exige conservar los límites del motivo. En particular, que un estudio omita la fritura no equivale a observar menos pérdidas al freír.

## Controles independientes J–Q

Las [ocho entradas sintéticas](../investigacion/tests/referencia/controles-v1.json) y su [clave separada](../investigacion/tests/referencia/clave-controles-v1.json) se revisaron antes del cambio del auditor y del ensayo con modelo. No son artículos ni amplían el denominador de A–I. J/K y P/Q repiten una afirmación con observaciones distintas: identificar los casos por el par **afirmación y observación**, nunca solo por el texto de la afirmación.

`investigacion.tests.comparacion.comparar_controles(evaluar)` baraja los ocho pares y solo lee la clave tras recibir todas las respuestas válidas. Devuelve la admisión, los positivos perdidos y las discrepancias de categoría. Un bloqueo no es una respuesta negativa: invalida el lote. Los controles verifican la interpretación de evidencia dada, no la capacidad de encontrar estudios.

Para comprobar el contrato sin red: `python -m unittest investigacion.tests.test_controles`.
