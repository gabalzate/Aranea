# Medir un intento del piloto

El servicio autorizado crea **un medidor por intento**, no por operación. Primero guarda el diagnóstico en `ejecutando`, con versión congelada, `intentos` positivo y modelo fijado. Para persistir debe existir la marca `Piloto`. El llamante inyecta ese mismo modelo en ambos agentes.

```python
medicion = MedidorPiloto(ejecucion)
try:
    for operacion, scope in pendientes:
        with medicion.etapa(operacion, 'investigador') as usage:
            datos = investigar(scope, clients=clientes, model=modelo, usage=usage)
        with medicion.etapa(operacion, 'auditor') as usage:
            resultado = auditar(datos, model=modelo, usage=usage)
        with medicion.etapa(operacion, 'redactor'):
            registrar_operacion(resultado, empresa_id=empresa_id)
finally:
    medicion.registrar()
```

Registrar fuera de la transacción que se revierte por fallo, **antes** de cambiar el estado o incrementar el intento. No agregar otro registro de consumo. El detalle y el único `IntentoCosto` se guardan juntos. Un intento repetido se rechaza. Para leer todos los intentos: `leer_mediciones(ejecucion, empresa_id=empresa_autorizada.pk)`.

- Una excepción conserva tiempo monotónico y uso conocido, marca la etapa parcial y se propaga. No se guardan mensajes, consultas, respuestas ni metadatos del proveedor.
- Dos contadores en cero en `RunUsage` no acreditan consumo nulo: quedan desconocidos, incluso si hay solicitudes. Solo el redactor determinista garantiza cero. El agregado parcial suma lo conocido; sin etapas, duración y consumo quedan nulos.
- `costo_cop` es una estimación con las tarifas provisionales de `telemetria.consumo`, no una factura. La reconciliación posterior corresponde al agregado.
- La duración de `redactor` en el [motor persistente](motor-piloto.md) incluye cerrar la operación en base de datos. En sombra solo mide la proyección de la ficha. No comparar estas duraciones como si midieran el mismo trabajo.
- En sombra, usar `MedidorPiloto(ejecucion, sombra=True)` sin marca obligatoria, consultar `medicion.detalles` y omitir `registrar()` y cualquier operación de persistencia del ejemplo. El medidor no impide escrituras de otras funciones.
