# ARANEA · Plan de validación científica de alimentos

**Decisión actual: conservar el piloto en sombra.** La combinación de investigador 35B y auditor Max llegó a redactar una hipótesis. No está lista para publicar: la única propuesta trataba una apreciación de 2005 como si describiera el conocimiento actual. La fecha de consulta de una fuente no actualiza sus conclusiones.

Este plan parte de la [sombra dual](sombra-dual.md). Las casillas son trabajo futuro, no resultados acreditados ni autorización para gastar créditos, desplegar o publicar. El primer cambio es reproducir el error de fecha con pruebas locales, sin consultar modelos.

## Qué debe mejorar

| Comprobación | Punto de partida | Condición para avanzar |
|---|---|---|
| Vigencia | Una revisión antigua se presentó como actual | Cero afirmaciones de actualidad sin comprobación temporal; fechas y límites legibles |
| Búsqueda de fritura | 40 registros brutos, siete resúmenes; cuatro trataban de captación biológica de lípidos | Obtener evidencia que mida el fenómeno alimentario o declarar el vacío sin inferir un resultado |
| Auditoría | 12 candidatas, 19 partes, una propuesta; un identificador interno quedó sin resolver | Cada propuesta íntegra, vinculada a pasajes suficientes y sin referencias internas opacas |
| Referencia A–I | 7/9 categorías, 9/9 decisiones de admisión | 9/9 categorías y 9/9 decisiones en un mismo lote |
| Controles J–Q | 7/8 casos cubiertos, bloqueo en L; sin puntuación | 8/8 categorías y 8/8 decisiones en su propio lote |

Un DOI correcto acredita identidad bibliográfica, no respaldo. Un fragmento literal puede ser irrelevante, incompleto o insuficiente para el alcance temporal de una afirmación. Un informe terminado tampoco prueba la calidad del contenido.

## Secuencia y entregables

Cada casilla corresponde a un cambio revisable con su prueba, documentación y evidencia de verificación. Registrar junto a ella el commit y el resultado antes de marcarla. Las etapas 1 y 2 pueden avanzar por separado tras fijar los controles; ambas alimentan la etapa 3. No iniciar una etapa pagada sin superar la validación local.

### 0. Fijar las reglas antes de cambiar el sistema

- [ ] **0.1 · Congelar la comparación.** Conservar sin cambios las entradas y claves de la [referencia v1](referencia-cientifica.md). Separar resultados por versión, modelo y lote. No incorporar las respuestas esperadas al contexto de los modelos.
- [ ] **0.2 · Preparar controles adicionales.** Un revisor científico define y aprueba, antes de cualquier inferencia, pares de ejemplos con la misma afirmación y distinta evidencia. Cubrir año conocido, ausente o discrepante; conclusión histórica frente a vigencia; absorción de aceite por un alimento frente a captación celular; transferencia de condiciones frente a resultado no medido. Conservar este conjunto aparte de A–I y J–Q.
- [ ] **0.3 · Reproducir los fallos.** Usar resúmenes públicos breves o ejemplos sintéticos, `FunctionModel` y proveedores simulados. Comprobar que las pruebas detectan la falsa actualidad, una referencia como `D2F5` sin resolver y un juicio directo incompatible. Registrar las condiciones iniciales, no solo los casos favorables.

**Salida:** criterios y ejemplos revisados, fallos reproducibles sin red y denominadores independientes. No cambiar una clave para hacer pasar el ensayo.

### 1. Vigencia y procedencia

- [ ] **1.1 · Preservar el año.** Seguir `AcademicResult.year` y `retrieval_date` desde [los registros](../investigacion/models.py) hasta la fuente utilizada por el [investigador](../informes/investigador.py), la auditoría y la ficha. Representar por separado año de publicación, fecha de consulta y fecha de corte de la revisión. No alterar `version_fuente`, la huella del texto ni la ubicación del pasaje. Si dos índices discrepan, conservar la discrepancia para revisión, sin elegir el año más reciente por defecto.
- [ ] **1.2 · Comprobar el alcance temporal.** Distinguir un resultado del estudio, una apreciación histórica y una afirmación de vigencia. Una fuente antigua no se descarta por su edad. Una opinión sobre el consenso actual exige una búsqueda de actualización documentada, fuentes posteriores pertinentes y revisión de evidencia contraria. Sin año fiable o actualización suficiente, no autorizar una conclusión de actualidad. Si se propone una reformulación histórica, volver a auditarla; el redactor no modifica la afirmación por su cuenta.
- [ ] **1.3 · Probar la presentación.** La [revisión](guia-revision.md) debe mostrar las tres fechas con su significado, distinguir «desconocido» de «no aplicable» y conservar los límites. Validar copias antiguas sin campos nuevos. Si se requiere persistencia, diseñar un cambio aditivo y comprobarlo solo en una base temporal antes de solicitar autorización de migración.

**Prueba decisiva:** la [revisión de 2005](https://europepmc.org/article/MED/15759750) puede justificar «en 2005, los autores consideraron…», pero no basta por sí sola para «actualmente se considera…». Consultarla hoy no debe cambiar esa decisión.

### 2. Recuperación bibliográfica específica para alimentos

- [ ] **2.1 · Delimitar el fenómeno.** Revisar la lista cerrada de [temas públicos](../informes/privacidad.py). Para fritura, probar expresiones generales como `oil uptake during food frying` y `acrylamide formation in fried foods`. Nunca interpolar datos de clientes, marcas, ingredientes privados, parámetros ni secuencias. Mantener cuatro índices, dos temas y cinco resultados por combinación en la primera comparación. Comprobar separación de caché por tema, empresa, versión y operación.
- [ ] **2.2 · Medir pertinencia sin ocultar resultados.** Contar por tema e índice registros brutos, documentos únicos por DOI/PMID, metadatos sin texto, resúmenes, textos completos accesibles y estudios que miden el resultado en la matriz prevista. Registrar por separado fuentes ajenas, nulas y contrarias. Contrastar la clasificación con una selección humana previa. No usar coincidencia léxica ni el número de resultados como medida de respaldo.
- [ ] **2.3 · Mejorar la lectura.** Ensayar con dobles la obtención de resúmenes y texto completo de acceso autorizado. Verificar identidad, versión, tipo de acceso, sección o posición y huella. Recuperar el contexto de oraciones cortadas sin inventar texto, páginas ni ubicaciones. No tratar un resumen generado como original. El [lector opcional](lector-orx.md) no se habilita por defecto; verificar su contrato real y permisos antes de cualquier conexión nueva.
- [ ] **2.4 · Hacer visibles los vacíos.** Para cada fenómeno indicar qué se midió, qué no se midió y qué no se pudo leer. Un error de proveedor no equivale a ausencia de evidencia: detener y registrar el fallo sin omitir la fuente ni repetir automáticamente. Si solo aparecen estudios fisiológicos, no afirmar que el alimento absorbió más o menos aceite.

**Salida:** los ejemplos de captación celular no sustentan absorción en fritura. Para declarar cubierto un fenómeno se exige al menos un pasaje pertinente con medición directa, validado por una persona. Un vacío explícito es un resultado seguro, pero no cuenta como cobertura del fenómeno ni demuestra que no existan estudios.

### 3. Auditoría coherente y redacción verificable

- [ ] **3.1 · Separar observaciones de decisiones.** Mantener 35B para síntesis y selección. Max recibe la afirmación y el corpus permitido, no la selección ni la conversación de 35B. Representar por separado alimento, tratamiento, resultado, límites, aplicabilidad y datos ausentes. Comprobar cada campo contra pasajes identificables; no usar texto de relleno para completar campos obligatorios.
- [ ] **3.2 · Validar combinaciones.** Probar esquemas por tipo de dictamen y mantener una validación determinista independiente en el [auditor](../informes/auditor.py). `directo` exige coincidencia de contexto y detalles respaldados. Una incompatibilidad admite una reparación local de forma; si persiste, bloquear. No volver a preguntar por una conclusión desfavorable válida ni sustituir el modelo. Diferenciar error de formato, fallo de transporte y dictamen científico.
- [ ] **3.3 · Alinear el criterio.** Extrapolación: se transfiere un efecto o mecanismo a otra matriz o condición. Insuficiencia: no se aporta el resultado pertinente. Parcial: se demuestra una parte, no toda la conclusión. Contradicción: se observa un resultado incompatible. Inaccesible: no hay pasaje utilizable. Revisar las fronteras con ejemplos nuevos sin adaptar las instrucciones a las letras de referencia.
- [ ] **3.4 · Resolver las referencias.** Todo identificador de fragmento en motivo, límite o texto visible debe resolverse a una fuente, versión y ubicación verificables o bloquear la propuesta. Verificar unidades, comparadores, términos técnicos, hipótesis, negaciones y división de oraciones. El [redactor](../informes/redactor.py) no debe añadir certezas, remendar frases recortadas ni emitir identificadores opacos. Cualquier edición que cambie el sentido exige nueva auditoría y decisión humana.

**Salida:** ninguna propuesta automática incoherente, sin contexto suficiente o con algún pasaje no localizable. Un control positivo completo debe llegar al revisor; rechazarlo todo no cuenta como éxito.

### 4. Comprobar el sistema sin créditos

- [ ] **4.1 · Pruebas de contrato.** Comprobar ausencia de fechas, fechas contradictorias, fuente repetida o ajena, frase cortada, negación, resultado nulo, reparación agotada, proveedor indisponible y cambio de modelo. Verificar que ninguna ruta escriba propuestas, costes ni publicaciones reales y que solo se use la caché privada de la base de ensayo.
- [ ] **4.2 · Regresión.** Ejecutar las pruebas focalizadas y después la suite completa en PostgreSQL temporal, con servicios simulados, sin credenciales reales. Revisar que el motor habitual, aislamiento entre empresas, versiones congeladas y copias publicadas siguen intactos. Comparar el número de pruebas omitidas y justificar cada omisión.
- [ ] **4.3 · Revisión independiente.** Un revisor distinto del autor comprueba los casos límite y la correspondencia literal. Separar el informe de calidad del informe de rendimiento. No reducir el corpus ni relajar condiciones para abaratar la auditoría.

Ejemplo desde un entorno de pruebas aislado con las dependencias instaladas:

```sh
export DJANGO_DB_NAME=aranea_rigor_pruebas
python -B manage.py test informes.test_investigador informes.test_privacidad_piloto \
  informes.test_protocolo informes.test_auditor informes.test_redactor \
  informes.test_sombra_dual investigacion.tests.test_controles
python -B manage.py test --parallel 4
```

### 5. Decidir si se autoriza una nueva comparación

- [ ] **5.1 · Proponer el ensayo.** Fijar versión, modelos, límites de tiempo y gasto, corpus, número de ejecuciones y criterio de detención antes de solicitar autorización. Las autorizaciones de ensayos anteriores no se reutilizan. Comparar primero sobre el mismo corpus congelado para aislar la auditoría; la recuperación natural se evalúa aparte.
- [ ] **5.2 · Solo con permiso**, ejecutar los lotes independientes y la operación sintética acordados. Sellar las respuestas antes de abrir cada clave. Un lote con bloqueos informa cobertura, no precisión. No mezclar ejecuciones ni seleccionar el mejor intento. Separar los casos sin inferencia y documentar los fallos con su consumo.
- [ ] **5.3 · Revisión de incorporación.** Cotejar manualmente **todas** las propuestas y exclusiones con sus pasajes, incluidas las fechas y objeciones. Registrar por etapa modelo solicitado y observado, llamadas, reparaciones, tokens, tiempo, coste estimado y mediciones parciales, sin conversaciones ni datos privados. Evaluar calidad antes de optimizar costes.

## Regla de decisión y reversión

**No avanzar** si falla cualquier umbral de la tabla, hay admisiones inseguras, positivos perdidos, referencias sin resolver, filtración de datos o una investigación incompleta. Conservar el resultado negativo y corregir la causa antes de plantear nuevos ensayos.

**Si todo pasa**, presentar el balance para decisión humana. La [sombra](motor-piloto.md) no se convierte en un diagnóstico de cliente. Una integración persistente de dos modelos necesitaría diseño y pruebas propios para fijar ambos modelos y medirlos por separado. La activación requiere otra autorización, un alcance mínimo por empresa y versión congelada, revisor designado, presupuesto y procedimiento de retirada.

**Detención:** interrumpir nuevas solicitudes piloto, supervisar las ya iniciadas sin reenviarlas automáticamente y verificar que las nuevas solicitudes vuelven al flujo anterior. No borrar evidencias ni reescribir publicaciones. Eliminar los pares de configuración no cancela trabajos en curso.
