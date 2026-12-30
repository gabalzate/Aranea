# Consultas privadas del piloto

El piloto no está activado. En una ejecución autorizada de diagnóstico en curso, el servicio toma la empresa del contexto autenticado, nunca del cuerpo de la petición. La versión debe estar congelada.

```python
from informes.privacidad import PilotScope

scope = PilotScope(empresa_id=tenant_id, version_id=version.pk,
                   ejecucion_id=run.pk, operacion_id=op.pk)
topics = scope.topics()
clients = scope.guard(research_clients)
results = clients.openalex.search(topics[0], limit=5)
```

- `Operacion.tipo` selecciona por coincidencia completa, sin distinguir mayúsculas ni espacios exteriores, una entrada de `_TOPICS`. Por ejemplo, `Fritura` permite `acrylamide formation` y `lipid uptake`. El tipo no se envía. No se infiere un tema desde la descripción.
- Usar solo estos temas como plan y como preguntas derivadas. Cada búsqueda, también en reintentos, exige coincidencia literal y límite entero de 1 a 100. La lista cerrada evita transmitir fragmentos acumulables de la fórmula o secuencia privada. `EgressFilter` rechaza incluso las colisiones que exigirían censura.
- Antes de almacenar o reutilizar metadatos, se buscan coincidencias con el contexto privado, incluidos pares de palabras consecutivas del texto libre, nombres de parámetros y valores con unidad. Los fragmentos compuestos solo por conectores comunes («de la») y los enteros sin unidad aislados no son identificadores. Es un control adicional, no un detector de cualquier paráfrasis. La protección primaria es que las consultas solo contienen temas públicos predefinidos.
- Ante `PilotBlocked` detener o remitir a revisión interna. Nunca reintentar con texto libre, registrar argumentos ni entregar clientes originales al agente. Los adaptadores son código de confianza: solo reciben tema y límite; no deben acceder al expediente ni registrar excepciones.

## Tipos del catálogo

| Tipo local | Únicas consultas permitidas |
| --- | --- |
| Horneado | `thermal degradation`, `acrylamide formation` |
| Mezclado/recubrimiento | `food dispersion stability`, `emulsion stability` |
| Secado a baja temperatura | `moisture diffusion`, `water activity` |
| Fermentación o Fermentacion | `food acidification`, `microbial metabolism` |

`Fermentacion` es un alias explícito. No se eliminan tildes en general ni se aceptan coincidencias parciales: `Secado` y `Horneado 173 C` se bloquean antes de contactar al proveedor.

## Reanudación con ResearchRunner

Inyectar `clients` y usar un plan determinista `ResearchPlan(sub_questions=list(topics))`. Revalidar `scope.topics()` antes de cada etapa externa. La verificación de citas no usa `ResearchClients`: limitarla a identificadores de resultados públicos, no a texto generado libremente.

`PilotSearch` reutiliza únicamente resultados bibliográficos no vacíos de búsquedas completadas. Volver a ejecutar con el mismo ámbito, fuente, tema y límite recupera esos resultados tras revalidarlos. No existe una API para guardar entradas del expediente, planes arbitrarios ni errores. Los demás pasos deben recalcularse o contar con su propia política. No usar el directorio compartido ni el guardado de excepciones del runner anterior: adaptar sus puntos de lectura/escritura para usar memoria efímera por invocación y no propagar errores originales.
