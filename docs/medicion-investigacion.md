# Cómo interpretar el consumo de investigación

Cada solicitud nueva conserva el modelo seleccionado: el diagnóstico al crear la ejecución y las mejoras web al entrar en cola. Las mejoras por consola toman la selección al crear la ejecución. Los reintentos mantienen el modelo; las solicitudes antiguas sin selección usan el modelo de configuración, no el elegido después en el panel.

- **Tiempo:** suma de las llamadas de investigación de cada intento, incluidas las fallidas. No incluye espera en cola ni revisión. Sin llamadas no se registra una duración.
- **Tokens:** se suman los datos disponibles del agente. Una medición parcial indica que falta el desglose de alguna llamada. Un dato ausente no equivale a cero.
- **Coste provisional:** por millón de tokens, 10 000 COP de entrada y 30 000 COP de salida. Si solo se conoce el total se aplica la tarifa de entrada. No es una factura. La conciliación posterior puede sustituir el coste sin borrar las mediciones.

No se reconstruyen consumos históricos ni se guardan preguntas o respuestas en estas mediciones.
