# ARANEA · Propuesta de telemetría y uso

**Borrador para discusión · 2 de diciembre de 2026**

¿Dónde se detiene el dueño de un producto? ¿Qué parte del diagnóstico consume
más trabajo de DatosCol? ¿Qué errores científicos se repiten? Para responder,
proponemos empezar con los hitos que el [plan de desarrollo](./plan-desarrollo.md)
ya necesita registrar. La propuesta se puede evaluar en papel con expedientes
de ejemplo antes de aprobar cualquier instrumentación.

## 1. Qué decisiones permitiría tomar

| Pregunta | Indicador propuesto | Decisión que orienta |
| --- | --- | --- |
| ¿Las empresas llegan a solicitar el primer diagnóstico? | De las empresas aprobadas en una misma semana, cuántas registraron un borrador y cuántas solicitaron su primer diagnóstico en los 30 días siguientes al alta. Contar cada empresa una vez por hito y usar solo cohortes con 30 días completos. | Si se acumulan borradores, revisar con los dueños qué dato o instrucción les impidió continuar. |
| ¿Cuánto espera el dueño? | Mediana del tiempo entre solicitud y primera publicación. Mostrar aparte la cantidad y antigüedad de las solicitudes abiertas, y el tiempo entre entrada a revisión y primera decisión de DatosCol. | Distinguir una cola de revisión creciente de una demora en investigación. |
| ¿Cuánto cuesta producir un diagnóstico aprobado? | Para una cohorte de solicitudes ya cerradas, sumar el costo de los intentos de IA, consultas externas de pago, cómputo atribuible y minutos efectivos de revisión valorados a la tarifa interna acordada. Dividir por los diagnósticos distintos que alcanzaron aprobación. Incluir en el numerador el trabajo de solicitudes cerradas sin aprobación. | Revisar un paso costoso, la capacidad de revisión o los supuestos de la tarifa comercial. |
| ¿Qué falla en la evidencia? | Entre los informes con primera decisión de revisión, contar la fracción devuelta o corregida por causa científica. Desglosar por categoría, por ejemplo fuente sin respaldo, baja comparabilidad o certeza excesiva. Las correcciones editoriales tienen categoría propia. | Si predominan las citas sin respaldo, revisar la selección de pasajes y repetir la evaluación con casos fijos. |
| ¿El dueño utiliza el resultado publicado? | De los productos con un primer diagnóstico publicado, cuántos lo abrieron y cuántos registraron una decisión en los siguientes 30 días. Para las fichas aprobadas para distribución, medir por separado cuántas tuvieron una primera descarga. | Investigar si el dueño encuentra el informe y si puede pasar del resultado a una decisión. La descarga acredita entrega del archivo. |
| ¿Qué parte del diagnóstico resuelve el acervo? | Para los diagnósticos aprobados por primera vez en el período, porcentaje de elementos resueltos solo con el acervo. Mostrar tres series separadas para operaciones, compuestos y referencias, con el desglose de resoluciones mixtas y nuevas (§2). | Contrastar el reuso con minutos de revisión y costo por diagnóstico en productos comparables. |

Los 30 días son la ventana acordada. Cada informe de métricas mostrará el
período, los conteos de base y la cobertura de los datos. Una cohorte pequeña
sirve para examinar casos. Un denominador cero da un indicador sin calcular.
Los casos de evaluación y las demostraciones se identificarían desde el origen
para poder leer por separado el uso real.

## 2. Qué habría que guardar

**Primera opción propuesta:** aprovechar los registros del servidor en
PostgreSQL. Las versiones, solicitudes, intentos y decisiones de revisión
ya documentan la operación. Para una pregunta que esos registros no contesten,
como la primera apertura del informe por el dueño, añadir únicamente el hito
necesario si se aprueba su recogida.

| Registro de origen | Datos mínimos para la medición |
| --- | --- |
| Alta y recorrido | Clave interna de empresa y, cuando corresponda, de producto o solicitud, hito, fecha, origen (cliente, evaluación o demo) y rol que actuó. |
| Resolución de un elemento | Diagnóstico, tipo de elemento, clave interna del elemento y resultado de su resolución. Se registra también cuando una consulta al acervo resuelve el elemento sin ejecutar al agente. |
| Intento de investigación | Solicitud, paso, intento, resultado o categoría de fallo, inicio y fin, modelo y versión de instrucciones. Tokens de entrada y salida, importe de API o cómputo atribuible, moneda y base de cálculo. |
| Trabajo de revisión | Identificador de revisión, fecha de entrada y de decisión, acción, categorías de motivo y minutos de trabajo activo del revisor (registrados con un temporizador editable o atajos de duración al enviar la decisión). El tiempo en cola se calcula aparte. |
| Uso posterior | Primera consulta de una revisión publicada por la empresa, decisión registrada y primera entrega correcta de una ficha aprobada. Para medir el hito basta su tipo, fecha y referencia interna. |

Una solicitud conserva su identificador durante los reintentos. Cada intento
real tiene su propia identidad y consumo. Al volver a procesar el mismo
registro se cuenta una vez. Por ejemplo, un fallo de búsqueda y su reintento
exitoso aportan dos intentos y, si se aprueba el informe, un diagnóstico. Un
importe desconocido queda pendiente de conciliación. La lectura de costos
indica moneda común, criterio de conversión y proporción de importes estimados
o faltantes.

**Ejemplo en papel, con cifras ficticias.** Dos solicitudes cerradas producen un
diagnóstico aprobado. La primera consume 7.000 COP entre dos intentos y 20
minutos de revisión. La segunda consume 3.000 COP y 10 minutos, y se cierra sin
aprobación. A la tarifa interna acordada de 90.000 COP por hora y sin otros cargos,
el costo por diagnóstico aprobado es 55.000 COP. Si la aplicación recibiera dos
veces el aviso de aprobación, el resultado seguiría siendo un diagnóstico.

### Cómo contar el reuso del acervo

En la primera aprobación se cuenta una vez cada etapa registrada del proceso,
cada compuesto distinto y cada referencia distinta del diagnóstico. Los
sinónimos y las citas repetidas remiten a la misma identidad. El registro de
resolución pertenece al diagnóstico y se actualiza aunque haya varios intentos.
Se usa como referencia el acervo vigente al solicitar el diagnóstico.

| Resultado | Criterio al aprobar |
| --- | --- |
| Acervo | Se resolvió con conocimiento ya aprobado y aplicable. |
| Nuevo | La resolución requirió investigación nueva y se sustentó íntegramente en ella. Un elemento incorporado al acervo durante la solicitud conserva este origen. |
| Mixto | Tanto el conocimiento previo del acervo como la investigación nueva contribuyeron a resolverlo. |

Dentro de cada tipo, la tasa de reuso completo es el número de elementos
**acervo** dividido por el total de **acervo + nuevos + mixtos**. Los pendientes
se muestran aparte con su conteo. Los reintentos suman consumo y costo aunque
consulten otra vez el mismo elemento. Metabase recibe los conteos agregados.

**Prueba en papel.** Un diagnóstico resuelve un compuesto desde el acervo sin
llamar al agente, otro con investigación nueva que requiere un reintento y un
tercero combinando ambas fuentes. Para compuestos se esperan tres elementos,
uno en cada categoría, y un reuso completo de un tercio. Los dos intentos del
segundo compuesto entran en el costo. Una referencia citada dos veces suma una
unidad en la serie de referencias y repetir la aprobación conserva los conteos.

## 3. Acceso, conservación y uso compartido

| Ámbito | Propuesta de acceso y contenido |
| --- | --- |
| Expediente y auditoría | La empresa accede a sus entregas. El personal autorizado de DatosCol puede reconstruir el trabajo y la aprobación desde el expediente privado. Allí permanecen fórmula, cantidades, pasajes, entradas del agente, respuestas e identidad del revisor. |
| Medición operativa | Acceso interno limitado a operación y revisión. Solo admite campos definidos y categorías cerradas. Se excluyen nombres, correos, texto libre, URL completas, documentos, consultas y contenido de modelos. Una clave interna se sigue tratando como vinculable a la empresa. |
| Análisis de producto | DatosCol consulta conteos, tasas y tendencias por período. El mínimo es de 3 empresas por grupo y se suprimen desgloses que permitan deducir la actividad de un cliente. En pilotos pequeños se trabaja bajo el acceso de cada expediente. |

Antes de recoger datos de clientes, acordar qué mediciones son necesarias para
prestar el servicio, cuáles son opcionales para mejorar el producto y qué se
explica a la empresa en cada caso. La ontología científica es de uso interno de
DatosCol y no incorpora datos privados de empresas, por lo que no depende de
esta autorización. Fijar plazos para detalle, agregados y copias de respaldo,
responsables de acceso y borrado, y qué ocurre al cancelar una cuenta o retirar
una autorización. Un informe de uso agregado conserva solo los desgloses
permitidos. La [ontología](./ontologia.md) mantiene sus propios criterios de
evidencia y certificación.

### Paneles internos con Metabase

Se incluirá desde la primera entrega **Metabase Open Source Edition**,
autoalojado por DatosCol y disponible bajo la licencia AGPL, para explorar los
indicadores de la sección 1. Por ejemplo, DatosCol podrá consultar el costo por
diagnóstico aprobado junto con los minutos de revisión y la tasa de reuso del
acervo para entender qué explica un aumento del costo.
[Licencia oficial de Metabase](https://www.metabase.com/license)

Django registraría los hitos en PostgreSQL. Las vistas de análisis calcularían
los indicadores y aplicarían los límites de agregación acordados. Metabase
consultaría exclusivamente esas vistas con una cuenta de solo lectura. Las
fórmulas, los informes de clientes y los textos enviados a los modelos
seguirían bajo los permisos del expediente privado.

## 4. Camino para decidir

1. **Durante la definición**, recorrer en papel una solicitud aprobada tras un
   reintento, una cerrada sin aprobación y un producto sin cribado. Calcular a
   mano costo, espera y correcciones. Pedir al revisor que identifique qué datos
   puede registrar razonablemente y qué decisión tomaría con cada resultado.
2. **Si se aprueba el desarrollo**, publicar las vistas de solo lectura sobre
   los hitos acordados en PostgreSQL y conectarlas a Metabase OSS desde la
   primera entrega. Conciliar los intentos con el consumo facturado y
   contrastar las decisiones de revisión con los expedientes. Registrar los
   huecos de medición al interpretar los primeros resultados.
3. **Tras los primeros ciclos**, DatosCol revisaría periódicamente uso, calidad
   y costo, elegiría un cambio concreto y compararía el mismo indicador antes y
   después, indicando tamaño y composición de las cohortes. Si aparece una
   pregunta que exige instrumentación de interfaz o un servicio especializado,
   documentar el beneficio, los datos que recibiría y su costo antes de elegirlo.

**Decisiones tomadas el 23 de diciembre de 2026:** los seis indicadores se
aprueban como base, sujetos al recorrido en papel del paso 1; ventana de
observación de 30 días; tarifa interna de 90.000 COP por hora para valorar el
tiempo; permisos según la sección 3; conservación de 12 meses para la medición
operativa, igual que el expediente, y sin límite para los agregados de producto;
mínimo de 3 empresas por grupo; revisión mensual a cargo de quien administra
DatosCol. Aprobar esta medición y autorizar el inicio del desarrollo siguen
siendo decisiones separadas, y la segunda está pendiente.
