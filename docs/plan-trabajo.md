# ARANEA · Plan de trabajo

**23 de diciembre de 2026 · documento interno de DatosCol**

Este plan convierte el [plan de implementación](./plan-implementacion.md) en
unidades de trabajo ejecutables: qué se hace, qué se entrega, cuándo se da por
terminada cada unidad y de qué depende. Las decisiones cerradas están en el
[plan de desarrollo, §6](./plan-desarrollo.md#6-decisiones).

**Decisión del 23 de diciembre de 2026: plataforma mínima primero.** El
responsable del proyecto autorizó iniciar el código y levantó la regla que
esperaba la definición completa. El trabajo empieza por una plataforma mínima
donde el dueño introduce su empresa, su producto, la fórmula y el proceso. El
resto de la definición se completa justo antes de la fase que la necesita.

**Decisión del mismo día: empresa nueva como primer caso.** La definición y las
pruebas empiezan con una empresa y un producto nuevos. El diagnóstico esperado
lo escribe DatosCol a medida que avanza el caso; los análisis previos de MANATA
y KAMBV quedan como referencia opcional.

---

## 1. Cómo leer este plan

- **Unidad (U).** Un bloque de trabajo con un entregable y una condición de
  terminación comprobable.
- **Depende de.** Unidades que deben estar terminadas antes.
- **Tamaño.** Estimación orientativa para una persona que desarrolla con apoyo
  de IA: **S** hasta 2 jornadas, **M** de 3 a 5 jornadas, **L** de 1 a 3 semanas,
  **XL** más de 3 semanas. Se ajusta con lo observado en el prototipo.
- **Necesita a una persona.** Decisiones, datos o accesos que el desarrollo no
  puede producir por sí solo.

Las unidades se ejecutan en orden. Dentro de una fase, las que no dependen una
de otra pueden avanzar en paralelo.

---

## 2. Lo que hace falta conseguir

| Qué | Para qué | Estado |
| --- | --- | --- |
| Datos de la primera empresa y de su primer producto: categoría, objetivo comercial, fórmula y proceso, y qué parámetros faltan | Primer caso real y arranque del catálogo del acervo | Se introducen en la plataforma mínima en cuanto exista |
| Tiempo del revisor de DatosCol | Diagnóstico esperado del primer caso y recorridos en papel | Por coordinar |
| Claves de API de NaN.builders y Tavily | Prototipo de investigación | Para crear antes del prototipo |
| Cuenta y servidor en Hetzner | Infraestructura | Para contratar antes de la fase de infraestructura |
| Textos de normas INVIMA aplicables | Acervo regulatorio | A reunir con cada caso |
| Marca del cliente (logo y color) | Ficha en PDF | Lo aporta cada empresa |
| Material de los pilotos (MANATA, KAMBV, Pitch, EXPERIMENT) y la carpeta `500-04-15-ARANEA` de la bóveda de Obsidian | Referencia opcional con un perfil distinto | No está en esta máquina; se usa si vuelve a estar disponible |

---

## 3. Fase A · Plataforma mínima

**Objetivo:** que el dueño pueda introducir su empresa, su producto, la fórmula
y el proceso, con los datos de cada empresa aislados de los demás.

| Unidad | Qué se hace | Entregable | Termina cuando | Depende de | Tamaño |
| --- | --- | --- | --- | --- | --- |
| **UA.1** Datos de la plataforma mínima | Fijar los campos de empresa, producto, versión, ingrediente, operación y parámetro, a partir de las clases de la ontología. Fijar cómo se aislán los datos de cada empresa. | Nota de datos y aislamiento | Cada entidad tiene sus campos y toda tabla de cliente lleva la empresa como clave obligatoria | — | S |
| **UA.2** Base técnica | Repositorio Git en esta carpeta, proyecto Django con HTMX, base de datos PostgreSQL con pgvector, migraciones y entorno de pruebas. | Proyecto que arranca en local | Las pruebas se ejecutan con un comando y la aplicación muestra su página inicial | — | M |
| **UA.3** Empresa y usuarios | Registro de empresa y usuarios, inicio de sesión, y aislamiento: ninguna consulta alcanza datos de otra empresa. | Módulo de cuentas | Una prueba automática demuestra que la empresa B no lee ni altera nada de la empresa A | UA.2, UA.1 | M |
| **UA.4** Producto, fórmula y proceso | Pantallas para dar de alta un producto, crear una versión en borrador, registrar ingredientes (con cantidad y unidad si existen) y los pasos del proceso en orden, marcando las etapas de maquila y los parámetros que faltan. | Pantallas de fórmula y proceso | Se crea un producto completo desde el navegador y queda guardado en una versión en borrador | UA.3 | L |
| **UA.5** Primer caso real | Introducir en la plataforma la primera empresa y su producto. Anotar los campos que falten o sobren en los formularios y corregirlos. | Primer caso cargado | El caso está completo en la plataforma y las correcciones de formulario están aplicadas | UA.4 | S |

**Necesita a una persona:** UA.5 necesita los datos de la primera empresa y de
su producto.

---

## 4. Fase B · Definición que falta

**Objetivo:** completar la definición justo antes de la fase que la usa. No
bloquea la plataforma mínima.

| Unidad | Qué se hace | Entregable | Termina cuando | Se necesita antes de | Tamaño |
| --- | --- | --- | --- | --- | --- |
| **UB.1** Preguntas de competencia del primer caso | Redactar las preguntas que la plataforma debe responder sobre el primer producto y anotar las trampas conocidas como comprobaciones. Nadie redacta de antemano un diagnóstico experto: la respuesta de referencia es la literatura científica que ARANEA encuentre, y DatosCol comprueba que cada afirmación quede respaldada por su fuente. | Preguntas de competencia y lista de comprobaciones | Cada pregunta del primer caso está escrita y la lista de comprobaciones incluye las trampas conocidas | El prototipo de investigación y el diagnóstico | S |
| **UB.2** Modelo de datos restante y contratos | Esquema del acervo y de la ontología dinámica, contratos de entrada y salida de cada tarea del agente y especificación del filtro de salida. Formatos del paquete de cribado y de sus resultados. | Modelo conceptual y contratos | Cada tarea tiene esquema de entrada y de salida; el filtro tiene reglas escritas y comprobables | El prototipo de investigación | L |
| **UB.3** Estados, permisos y telemetría en papel | Máquinas de estado (versión, ejecución, revisión, aseveración, solicitud de cribado, muestra, ficha), matriz de permisos y doble revisión. Recorrer con el revisor los casos de aceptación y los ejemplos de telemetría. | Especificación de estados y permisos | El revisor valida los recorridos en papel y cada transición tiene guardas y efectos | La cola de revisión y la telemetría | L |
| **UB.4** Acervo y catálogo | Con cada caso, registrar con fuente, vigencia y condiciones de aplicación: operaciones y rangos de parámetros, compuestos y familias, dianas y estructuras, método de cribado, normas INVIMA y referencias. | Catálogo del acervo | Cada registro del acervo tiene fuente, vigencia y condiciones de uso | Crece con cada producto; imprescindible para la estimación de maquila | L |

**Necesita a una persona:** UB.1 y UB.3 requieren al revisor de DatosCol, que
revisa y valida; UB.4 requiere los textos normativos y las fuentes.

---

## 5. Fase 1 · Prototipo de investigación y evaluación de modelos

**Objetivo:** resolver primero lo más incierto: si el agente investiga con citas
comprobadas, sin filtrar datos y a un costo asumible.

| Unidad | Qué se hace | Entregable | Termina cuando | Depende de | Tamaño |
| --- | --- | --- | --- | --- | --- |
| **U1.1** Paquete `investigacion` | Crear el paquete de Python independiente, sin dependencias de Django, con modelos Pydantic y conexión a NaN.builders por configuración. | Paquete instalable | Se ejecuta una consulta de prueba contra un modelo de NaN.builders | UA.2, UB.2 | S |
| **U1.2** Herramientas de búsqueda | Clientes de OpenAlex, Europe PMC, Crossref y PubMed con reintento y límite de peticiones; búsqueda web con Tavily; lector de páginas; caché local del servicio de ontologías del EBI. | Herramientas de búsqueda | Cada fuente devuelve metadatos estructurados y degrada de forma visible cuando falla | U1.1 | M |
| **U1.3** Verificador de citas | Lógica sin IA: resolver cada DOI y PMID contra la fuente oficial y reconstruir la cita solo con metadatos autorizados; adjuntar el pasaje y su ubicación a cada aseveración. | Verificador de citas | Una cita inventada queda en pendiente o se retira, nunca pasa como válida | U1.2 | M |
| **U1.4** Filtro de salida y ejecución por pasos | Implementar el filtro según UB.2, con seguimiento acumulado por tarea, y la ejecución reanudable en cuatro pasos (plan, búsqueda, síntesis, verificación) con costo, duración y versiones guardadas. | Filtro y ejecutor de pasos | Un test automático demuestra que no salen identificadores ni proporciones completas, ni en una llamada ni en varias; una ejecución interrumpida se reanuda desde el último paso válido | U1.1, UB.2 | L |
| **U1.5** Benchmark de modelos | Ejecutar todos los modelos útiles del catálogo de NaN.builders sobre las preguntas de competencia del primer caso y puntuar: citas resueltas y cero DOI inventados, correspondencia entre pasaje y afirmación, fluidez en español y cumplimiento del esquema, costo y latencia. | Informe de comparación | Hay un modelo por defecto y un modelo de embeddings elegidos, con costo por diagnóstico aprobado medido | U1.2 a U1.4, UB.1 | M |

**Necesita a una persona:** la correspondencia entre pasaje y afirmación del
benchmark la puntúa DatosCol; las claves de API las crea el responsable.

---

## 6. Fase 2 · Infraestructura, ontología y cuentas completas

**Objetivo:** servidor seguro, ontología gestionada y ciclo de vida de las
cuentas.

| Unidad | Qué se hace | Entregable | Termina cuando | Depende de | Tamaño |
| --- | --- | --- | --- | --- | --- |
| **U2.1** Servidor y despliegue | Provisionar Hetzner con entornos de staging y producción separados, cortafuegos, acceso solo por clave SSH y Coolify gestionando web, trabajador, PostgreSQL con pgvector y Metabase. Respaldo diario cifrado y restauración probada. Correo transaccional con SPF, DKIM y DMARC. | Infraestructura operativa | Una restauración de respaldo se ejecuta sin errores y el correo llega | Cuenta en Hetzner | M |
| **U2.2** Aprobación de empresas y cancelación | Cola de aprobación del registro de empresa y ciclo de cancelación: 30 días de solo lectura, bloqueo del portal, conservación de 12 meses y borrado. | Cuentas completas | Se recorre en la aplicación el caso de cancelación a los 15 y a los 45 días | UA.3, U2.1 | M |
| **U2.3** Acervo y ontología | Modelos del acervo estructurado y de la ontología dinámica, búsqueda por significado con pgvector y comando para regenerar vectores al cambiar de modelo. | Capa de datos científica | Una búsqueda por significado encuentra un concepto por un sinónimo | UA.2, UB.2, U1.5 | M |
| **U2.4** Gobierno de la ontología | Versiones candidatas, retirar en vez de borrar, contador de recurrencia, analizador de impacto, ejecutor de preguntas de competencia y certificación con doble revisión para dianas y normas. | Motor de gobierno | Una versión que falla una pregunta de competencia no se certifica | U2.3 | L |
| **U2.5** Taller de ontología (v1) | Vistas de jerarquía, ficha de concepto, propuestas, contradicciones, diferencias entre versiones y preguntas de competencia. | Interfaz del taller | DatosCol acepta, fusiona o rechaza una propuesta sin tocar código | U2.4 | M |
| **U2.6** Ontología inicial y Metabase | Cargar la ontología 1.0 y el acervo disponible; verificar las preguntas de competencia. Conectar Metabase con un usuario de solo lectura a las vistas agregadas. | Datos iniciales y paneles | Todas las preguntas de competencia tienen respuesta correcta; Metabase no alcanza ninguna tabla privada | U2.5, UB.4, U2.1 | M |

---

## 7. Fase 3 · Primer recorrido completo

**Objetivo:** llevar un producto desde su versión en borrador hasta el
diagnóstico publicado, con telemetría.

| Unidad | Qué se hace | Entregable | Termina cuando | Depende de | Tamaño |
| --- | --- | --- | --- | --- | --- |
| **U3.1** Estimación de parámetros de maquila | Ofrecer el rango aprobado cuando aplica, pedir el dato decisivo que falte y, si no hay rango comparable, crear una investigación para revisión de DatosCol. | Estimación con procedencia | Se recorren los dos casos de secado del plan: rango ofrecido y paso a investigación | UA.5, U2.3, UB.3 | M |
| **U3.2** Congelación y diagnóstico reanudable | Solicitar análisis congela la versión; ejecución por pasos con el paquete `investigacion`; registro de la resolución de cada elemento; reutilización de conclusiones en versiones derivadas. | Diagnóstico de una versión | El primer caso se diagnostica de extremo a extremo y un fallo se reanuda desde el último paso válido | U3.1, U1.5, U2.2, UB.3 | XL |
| **U3.3** Cola de revisión e invalidación | Cola con avisos, controles por capa, cita y pasaje, edición con motivo, devolución de un paso y publicación con constancia. Motor de invalidación que rastrea revisiones afectadas, bloquea descargas y registra avisos. | Revisión e invalidación | Se simula una devolución del revisor y una invalidación a los 15, 45 días y tras un borrado | U3.2 | L |
| **U3.4** Telemetría | Hitos de uso posterior, esquema de solo lectura con los seis indicadores, exclusión de casos de evaluación y mínimo de 3 empresas por desglose. | Vistas de telemetría | Las vistas coinciden con los ejemplos en papel de costo y de reuso del acervo | U3.2, U2.6 | M |
| **U3.6** Propuesta de tipo de operación | A partir de la descripción que el dueño escribió, ARANEA propone un tipo de operación de la ontología para cada paso sin clasificar; el dueño confirma o corrige. | Pasos clasificados | Todo paso sin tipo recibe una propuesta y el dueño puede aceptarla desde la misma pantalla | U3.2, U2.3 | M |
| **U3.5** Aceptación del primer recorrido | Ejecutar las pruebas de la puerta: cada afirmación del diagnóstico del primer caso está respaldada por una fuente verificada que el revisor comprueba, un segundo producto de perfil distinto completa su diagnóstico, una operación nueva se añade desde el taller sin cambios de código, y pasan las pruebas de aislamiento entre empresas, resiliencia, auditoría de salida y telemetría. | Acta de aceptación | Todas las pruebas pasan | U3.1 a U3.4 | M |

---

## 8. Fase 4 · Recorrido científico y comercial completo

**Objetivo:** completar desde la composición hasta la ficha para distribuidores.

| Unidad | Qué se hace | Entregable | Termina cuando | Depende de | Tamaño |
| --- | --- | --- | --- | --- | --- |
| **U4.1** Composición y mejoras | Cálculo determinista de cantidades con procedencia y certeza heredadas; opciones de mejora ordenadas por criterios explícitos. | Composición y mejoras | La composición publica cifras con su procedencia y la mejora cita beneficio, riesgo y forma de comprobarlo | U3.5 | L |
| **U4.2** Atributos y decisiones | Candidatos con su vía de evidencia y reglas del acervo e INVIMA; registro de decisiones con la regla de rango y solicitud de cribado o ensayo. | Atributos y decisiones | Un candidato composicional avanza aunque otro tenga cribado pendiente | U4.1 | L |
| **U4.3** Mesa de cribado | Cola de solicitudes, paquete exportable con manifiesto, importación con validación de identificador, formato y suma de control, y aplicación del veredicto de redocking a la certeza. | Cribado | Reimportar el mismo resultado conserva una sola entrega | U4.2 | M |
| **U4.4** Validación y laboratorios | Vista de validación para el cliente y mesa de laboratorios para DatosCol: muestras, lotes, informes y resultados analíticos que actualizan la certeza. | Validación | Un resultado de laboratorio entra como medición y pasa por revisión | U4.2 | M |
| **U4.5** Ficha de evidencia | Marca del cliente, plantilla con WeasyPrint que une procedencia, certeza y condiciones en cada bloque, leyendas fijas, aprobación del texto y bloqueo de descarga al invalidarse. | Ficha en PDF | La ficha conserva las tres indicaciones de un caso y no puede ocultar leyendas | U4.2, U3.3 | M |
| **U4.6** Comparación de versiones | Vista lado a lado de dos versiones: cambios, conclusiones reutilizadas o reabiertas e historial de revisiones. | Comparador | Dos versiones se comparan con enlaces al origen de cada conclusión | U4.1 | S |

---

## 9. Fase 5 · Cobro, endurecimiento y lanzamiento

| Unidad | Qué se hace | Entregable | Termina cuando | Depende de | Tamaño |
| --- | --- | --- | --- | --- | --- |
| **U5.1** Wompi | Pasarela de pago con webhook verificado e idempotente; plan CREYENTES y suscripción mensual; enlace entre cancelación y ciclo de conservación. | Cobro | Un pago repetido no duplica la suscripción y una cancelación inicia los 30 días | U4.6 | M |
| **U5.2** Endurecimiento | Lista de verificación de seguridad: aislamiento, permisos, CSRF, validación de archivos subidos y pruebas del filtro de salida. Simulacro de respaldo y restauración. Alertas de cola detenida, errores de API, correos rebotados y recursos. | Informe de seguridad | Todas las comprobaciones pasan y las alertas se disparan en una prueba | U5.1 | M |
| **U5.3** Procedimientos y lanzamiento | Procedimientos del revisor: escalados, seguimiento de correos rebotados y revisión mensual de métricas. Puesta en producción. | Lanzamiento | DatosCol da de alta la primera empresa real | U5.2 | S |

---

## 10. Después de la versión 1

- Exploración visual del grafo de ontología (Cytoscape.js), cuando el número de conceptos lo justifique.
- Exportación a OWL o SKOS, cuando exista un consumidor externo.
- Inferencia en servidor propio, si el volumen, la latencia o el costo lo aconsejan.
- Tramos de tarifa, cuando exista el costo real por diagnóstico aprobado.

---

## 11. Puntos de control

| Punto | Qué se decide |
| --- | --- |
| Fin de la plataforma mínima | El primer caso real está introducido y los formularios se corrigen con lo observado |
| Fin del prototipo de investigación | Modelo por defecto, modelo de embeddings y costo por diagnóstico |
| Fin del primer recorrido completo | El producto es utilizable de extremo a extremo para un diagnóstico |
| Fin de la Fase 5 | Primer cliente real en producción |
