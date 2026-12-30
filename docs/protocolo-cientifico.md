# Referencias y recuperación del piloto

`D2F3` significa «tercer fragmento del segundo documento accesible de este corpus». Es una dirección temporal: el servidor la resuelve contra la fuente original con su ubicación y versión. El modelo no elige el DOI, el texto citado ni la ubicación. Ni la clave ni el orden de la respuesta acreditan respaldo científico.

Una respuesta estructuralmente inválida permite **una sola reparación local** dentro del mismo intento, con el mismo modelo y contador. Se abre otra conversación sin herramientas, mensajes previos, excepciones ni respuestas rechazadas. El ámbito se comprueba antes y después, también cuando falla el modelo. El límite de 160.000 caracteres incluye los identificadores y la serialización JSON de cada entrada.

Antes de reparar, los dos agentes comprueban también los identificadores desconocidos recibidos como texto. No se devuelven al modelo. Una selección no interpretable como lista ni siquiera se usa para reconstruir referencias.

No se repite un juicio por ser adverso ni una llamada fallida por transporte o privacidad. Si la reparación falla, se detiene la operación; no se publica un resultado parcial. Esto no reinicia búsquedas o tareas, ni sustituye la autorización necesaria para reanudar una operación fallida. El tiempo y el uso que el proveedor comunique también cuentan en la [medición](medicion-piloto.md).
