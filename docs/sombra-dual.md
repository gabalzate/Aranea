# Investigación y auditoría independientes en sombra

**Estado: en pruebas, sin activar.** La separación permitió completar una investigación sintética. No bastó para demostrar la vigencia de las conclusiones. Ver el [plan de validación científica](plan-rigor-cientifico.md).

## Contrato del ensayo

`informes.sombra_dual.sombra_dual(ejecucion, investigador=..., auditor=..., clientes=...)` recibe modelos y clientes bibliográficos de confianza. No es una opción de la web, la cola ni el diagnóstico persistente. No modifica la selección global.

Usar solo un diagnóstico sintético, congelado y activo, con intento positivo y modelo `qwen4-35b-a3b` en una base efímera. El [ámbito del piloto](privacidad-piloto.md) puede escribir caché privada. No compartir el identificador con otro diagnóstico.

- `qwen4-35b-a3b` propone afirmaciones y selecciona pasajes. Solo esta etapa recibe los clientes bibliográficos.
- `qwen4-max` divide el texto y contrasta cada parte con el corpus permitido. No recibe el historial de conversación ni la selección del investigador.
- ARANEA aplica las reglas de admisión y produce fichas literales para revisión humana sin otro modelo. En sombra no persiste ni publica resultados.

La llamada devuelve resultados y detalles en memoria. Cada detalle identifica la etapa y el modelo (`None` para redacción). Se verifica el nombre configurado y el emitido en cada respuesta. Esto no acredita el funcionamiento interno del proveedor. Un fallo bloquea la operación sin sustitución. Las tarifas internas no constituyen una factura.

## Límites observados

En la prueba de fritura con material bibliográfico público, siete resúmenes permitieron contrastar doce candidatas. Cuatro resúmenes sobre captación de lípidos en sistemas biológicos no demostraban absorción de aceite por alimentos al freír. De diecinueve partes auditadas se generó una sola propuesta. Una [revisión de 2005](https://europepmc.org/article/MED/15759750) se interpretó como conclusión vigente; la ficha conservó un identificador de fragmento sin resolver. No aprobar la propuesta en esos términos.

En los [lotes ciegos](referencia-cientifica.md), A–I alcanzó 9/9 decisiones de admisión y 7/9 categorías. J–Q quedó incompleto por un dictamen incompatible. No puntuarlo ni completar resultados mezclando ejecuciones. Los [límites de la comparación](comparacion-cientifica.md) y la [validación en sombra](validacion-sombra.md) se evalúan por separado.

Prueba local sin créditos: `DJANGO_DB_NAME=aranea_dual_test python -B manage.py test informes.test_sombra_dual`. Cualquier uso de proveedores reales requiere autorización independiente.
