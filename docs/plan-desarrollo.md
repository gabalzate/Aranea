# ARANEA · Plan de desarrollo

**Borrador 3 · 2 de diciembre de 2026 · documento interno de DatosCol**

ARANEA tendrá un flujo común para analizar productos de distintas empresas de
alimentos y bebidas. La definición empieza con una empresa y un producto
nuevos; los análisis previos de MANATA y KAMBV quedan como referencia opcional
(decisión del 23 de diciembre de 2026).

**Fase actual: plataforma mínima.** El 23 de diciembre de 2026 el responsable
del proyecto autorizó iniciar el código por una plataforma mínima (empresa,
producto, fórmula y proceso) y dejó el resto de la definición para justo antes
de la fase que la necesite, según el [plan de trabajo](./plan-trabajo.md). La [ontología](./ontologia.md) define el vocabulario científico.

La [propuesta de telemetría](./telemetria.md) recoge las decisiones de medición
acordadas.

Origen del material: la propuesta de servicio y el plan del video están en la
bóveda de Obsidian, carpeta `500-04-15-ARANEA`. El trabajo científico de los dos
pilotos está en `~/Documents/CRIBADO` (MANATA, KAMBV, Pitch, EXPERIMENT).

---

## 1. Qué es ARANEA

Plataforma donde el dueño de una empresa de alimentos o bebidas de origen
natural analiza cómo fabrica su producto, lo compara con prácticas documentadas,
decide qué mejorar y reúne evidencia para presentarlo a un distribuidor. El
análisis ordinario es autogestionado con apoyo de IA; DatosCol interviene como
puente con los laboratorios y, en la primera etapa, revisa todo lo que la IA
produce antes de que el cliente lo vea.

---

## 2. Secciones de la plataforma

### 2.1 Para el dueño del producto

| Sección | Qué hace el dueño | Paso del flujo |
| --- | --- | --- |
| **Portafolio** | Ve sus productos, su estado y cuáles están activos en el período | 1, 9 |
| **Expediente del producto** | Objetivo, versión vigente, datos pendientes, preguntas abiertas | 1 |
| **Fórmula y proceso** | Registra ingredientes y el paso a paso; marca etapas de maquila y lo que falta | 1 |
| **Diagnóstico** | Lee el mapa de producción y la comparación internacional por operación, con fuente y grado de comparabilidad | 2 |
| **Composición** | Revisa el inventario estimado del producto terminado, cada cifra con su procedencia | 3 |
| **Mejoras** | Compara opciones de proceso y formulación ordenadas por pertinencia | 4 |
| **Atributos y declaraciones** | Ve cada candidato, su evidencia directa y los estudios que aún requiere | 4 |
| **Decisiones** | Registra la decisión de inversión por hipótesis (incluido solicitar cribado o ensayo de laboratorio), con la regla de rango | 5 |
| **Validación** | Sigue el laboratorio elegido, las muestras y los lotes; recibe el informe | 6, 7 |
| **Ficha de evidencia** | Descarga el PDF con su marca para conversar con el distribuidor | 8 |
| **Versiones** | Registra un cambio de receta o proceso y compara versiones | 9 |

No hay sección de chat: la IA no conversa.

### 2.2 Para DatosCol

| Sección | Para qué |
| --- | --- |
| **Cola de revisión** | Contrastar aseveraciones con sus fuentes, corregir, devolver y aprobar revisiones |
| **Mesa de cribado** | Gestionar las solicitudes de cribado iniciadas desde Decisiones por candidato y versión, exportar paquetes y revisar los resultados importados |
| **Mesa de laboratorios** | Registrar el laboratorio elegido y cargar los informes |
| **Cuentas** | Aprobar el registro de empresas y gestionar accesos |
| **Taller de ontología** | Tramitar propuestas y contradicciones y certificar versiones. La exploración visual del grafo queda para una entrega posterior |

---

## 3. Comportamiento acordado

### 3.1 Navegación y secciones bloqueadas

El dueño se mueve libremente entre secciones. Las que dependen de datos que la
plataforma todavía no tiene aparecen atenuadas con un aviso de qué falta.

| Sección | Se habilita cuando | Aviso mientras está bloqueada |
| --- | --- | --- |
| Portafolio, Expediente, Fórmula y proceso | Siempre | — |
| Diagnóstico | Se puede solicitar con ingredientes y etapas registrados. Se puede leer al publicarse | «Completa tus ingredientes y tu proceso» o estado de la solicitud |
| Composición | Se puede solicitar con cantidades de ingredientes en la versión. Se puede leer al publicarse | «Añade las cantidades de los ingredientes» o estado de la solicitud |
| Mejoras | El diagnóstico está publicado | «Esperando el diagnóstico» |
| Atributos y declaraciones | La composición está publicada. Cada candidato indica sus propios requisitos de evidencia | «Esperando la estimación de composición» |
| Decisiones | Hay al menos una mejora o un atributo candidato | «Todavía no hay opciones que decidir» |
| Validación | Una decisión pide ensayo de laboratorio | «No se ha decidido ningún ensayo» |
| Ficha de evidencia | Hay una decisión sobre un atributo y DatosCol ha aprobado para distribución el texto y el respaldo que mostrará la ficha | «Falta decidir sobre un atributo» o «Ficha en revisión» |
| Versiones | Siempre; comparar exige dos versiones | «Registra un cambio para poder comparar» |

### 3.2 La IA y la compuerta de revisión

El dueño ve el estado de su solicitud y accede al contenido una vez publicado.
DatosCol revisa cada salida de IA. La unidad que se aprueba es una **revisión
del informe**, con sus aseveraciones, sus fuentes y las versiones de producto y
ontología utilizadas. Durante la etapa CREYENTES no se publica un plazo fijo de
respuesta (SLA) y un solo revisor de DatosCol puede corregir y aprobar informes,
conservando el historial completo de auditoría.

| Situación | Acción y resultado |
| --- | --- |
| Una ejecución falla | DatosCol ve el paso y la causa. Puede reanudar desde el último paso válido. El dueño ve que la solicitud requiere atención. |
| Una revisión entra en la cola | DatosCol recibe un aviso en la plataforma y por correo. El revisor comprueba las fuentes y registra su decisión. |
| El revisor detecta un error | Puede corregir la redacción con motivo registrado o devolver el paso afectado para rehacerlo. Un cambio de evidencia o certeza exige revisar las conclusiones dependientes antes de aprobar. Se conserva el historial. |
| DatosCol publica | Queda constancia de quién aprobó qué revisión y cuándo. El dueño recibe un aviso en la plataforma y por correo, y puede consultar esa revisión. |
| Se invalida evidencia publicada | DatosCol rastrea las revisiones afectadas, incluidas las que reutilizaron la aseveración. Marca la revisión histórica, suspende la descarga para distribución y avisa en la plataforma y por correo. Registra la confirmación del dueño o el seguimiento manual pendiente. Para cuentas canceladas se aplica §3.5. |

### 3.3 Versiones

El dueño prepara un **borrador** editable. Al elegir **Solicitar análisis**,
confirma los datos, incluidas las aproximaciones identificadas. La solicitud
congela esa versión de fórmula y proceso e inicia la ejecución del análisis
elegido. Guardar un formulario conserva el borrador. Una solicitud duplicada
recupera la ejecución existente.

Una corrección de cantidad o proceso abre un borrador derivado. Al solicitar el
diagnóstico de la nueva versión, se comprueba cada conclusión publicada contra
los datos, supuestos y fuentes de los que depende. Si siguen vigentes, la
revisión nueva puede reutilizarla y enlaza la aseveración y la revisión de
origen. Si una cantidad cambia la comparabilidad o faltan datos para decidirlo,
se reabren esa conclusión y las que dependen de ella. DatosCol revisa el
resultado antes de publicarlo para la versión nueva. La revisión de origen
conserva el contexto en el que se publicó.

Un reintento de cálculo usa la misma versión congelada. Una corrección editorial
produce otra revisión del informe. El expediente permite consultar las revisiones
anteriores y ver cuál está vigente para cada versión del producto.

### 3.4 Datos de maquila ausentes

Si el dueño no consigue las condiciones de una etapa que ejecuta un tercero,
puede pedir una estimación antes de congelar el borrador. Para cada parámetro
faltante, la plataforma puede ofrecer de inmediato un rango aprobado si su
fuente está vigente y sus condiciones de aplicación coinciden con las del
producto, la etapa y el equipo. Muestra el rango, la unidad y la fuente, con la
marca **estimado**. Si falta una condición decisiva, pide ese dato al dueño.
Cuando la aplicabilidad sigue incierta o falta un rango comparable, la
estimación pasa a investigación y revisión de DatosCol, incluso si la operación
ya figura en el catálogo. Sin respaldo suficiente, el parámetro queda pendiente.
El dueño puede aceptar la estimación o aportar un valor con su procedencia. Aceptar un valor
típico conserva su carácter estimado. El informe marca las operaciones
aproximadas. Las conclusiones que dependen de ellas heredan esa marca y nunca
alcanzan certeza confirmada.

### 3.5 Cuentas, permisos y cancelación

El dueño registra su empresa y DatosCol aprueba el registro. Varios usuarios por
empresa, todos con los mismos permisos.

El dueño puede descargar las fichas aprobadas que sigan vigentes. Al cancelar,
dispone de **30 días** de solo lectura para exportar entregas. El expediente
privado se conserva hasta **12 meses desde la cancelación** para facilitar una
reactivación, salvo borrado anticipado solicitado por la empresa.

| Si una ficha pierde vigencia… | Cómo se avisa y se confirma |
| --- | --- |
| Durante los 30 días de exportación | Se bloquea la descarga de la ficha afectada. El dueño recibe el aviso en el portal y por correo. Puede acusar recibo sin editar el expediente. |
| Una vez cerrado el acceso, mientras se conserve el expediente | DatosCol usa el contacto registrado para indicar por correo el identificador y la revisión de la ficha y pedir que se retire de circulación. El dueño puede confirmar respondiendo al correo. DatosCol registra la respuesta o el seguimiento manual, incluso si el mensaje rebota. El acceso al portal sigue cerrado. |
| Después del borrado efectivo, anticipado o al vencer la conservación | Se eliminan el contacto y el vínculo entre empresa y entregas. Una invalidación posterior puede registrarse en el acervo, pero ya no es posible identificar al destinatario para un aviso individual. Al cancelar o pedir el borrado se explica este límite. |

El aviso identifica la revisión que debe retirarse, incluidas las copias ya
descargadas que la empresa haya distribuido. La confirmación acredita recepción
del aviso. Al tramitar un borrado, DatosCol comunica las invalidaciones ya
conocidas al contacto disponible antes de eliminar el vínculo, sin condicionar
el borrado a su respuesta.

### 3.6 Cobro

Pago dentro de la plataforma con **Wompi**. Se desarrolla al final. El modelo
comercial vigente es la mensualidad por empresa con tarifa decreciente por
productos activos; la etapa CREYENTES es un pago único de $500.000 COP por un
producto activo durante seis meses.

### 3.7 Laboratorios y firma regulatoria

DatosCol coordina la selección del laboratorio dentro de la suscripción, pero
el laboratorio factura directamente al cliente el ensayo y el transporte (si se
requiere una coordinación adicional por ronda, se cotiza por separado fuera de
la plataforma). ARANEA solo registra el laboratorio elegido y el informe
recibido, asociado a muestra, lote y versión.

La firma regulatoria formal queda fuera del alcance de la v1: ARANEA señala los
requisitos normativos aplicables y remite al cliente con especialistas
regulatorios aliados de DatosCol cuando necesite revisión o firma formal ante
el INVIMA.

### 3.8 Cribado molecular

ARANEA **exporta un paquete de cribado** (moléculas, dianas, parámetros).
DatosCol lo ejecuta fuera de la plataforma, en su equipo o en el clúster AMD, y
sube un archivo de resultados con formato fijo que ARANEA incorpora al
expediente. No se guardan credenciales de terceros en la plataforma.

El dueño inicia la solicitud de cribado desde **Decisiones** para los candidatos
que decide respaldar, y DatosCol la encola y ejecuta desde la **Mesa de cribado**.
Cada solicitud pertenece a un candidato y a una versión congelada.
La mesa comprueba el identificador del paquete, la versión y el formato al
importar. Reimportar el mismo resultado conserva una sola entrega. Un candidato
composicional sigue sus requisitos de medición aunque otros candidatos del
mismo producto tengan un cribado pendiente.

El software confirmado en `~/Documents/CRIBADO`: **AutoDock Vina 1.2.7** con
**vinardo** como segunda función de puntuación para consenso, **RDKit** y
**Meeko** para preparar ligandos, **Open Babel**, **reduce** para hidrógenos, y
**PDB**, **PubChem** y **ChEMBL** como fuentes. Es cómputo de CPU, no de GPU: la
ronda 1 de KAMBV fueron 322 pares en 73,3 horas-CPU más 52,3 horas de
comprobaciones de fiabilidad.

### 3.9 Alcance inicial

Alimentos y bebidas. Español únicamente. Las variedades que se venden en
paralelo son productos distintos y cada uno cuenta para el cobro.

### 3.10 Confidencialidad, ontología interna y política de inferencia

La ontología y el acervo (nivel 2 en `ontologia.md`, sección 6.7) son una base
de conocimiento científico de uso interno de DatosCol: reúnen únicamente
conceptos generales y fuentes verificables —tipos de operación, familias de
compuestos, dianas validadas, normas, referencias comprobadas y patrones
mecanísticos— y nunca datos privados de clientes (nivel 3: fórmulas, cantidades,
proveedores, resultados analíticos ni decisiones comerciales). Por eso el
crecimiento de la ontología no requiere un consentimiento de reuso por cliente;
los términos del servicio explicitan esta separación y la confidencialidad del
expediente privado.

Las consultas, búsquedas vectoriales y descargas de expedientes se limitan a
la empresa autorizada. El índice común contiene solo conceptos y fuentes
aprobados. El portal, la base de datos y Metabase corren en un servidor privado
de DatosCol en Hetzner, gestionado con **Coolify**. Para la inferencia de
modelos se usará la API de **NaN.builders** como pasarela externa. Sus modelos,
incluidos los servidos por proveedores externos, se usan a criterio del
responsable del proyecto, sin exigir una confirmación de retención a la
pasarela ni a sus proveedores (decisión del 23 de diciembre de 2026). Antes de
procesar datos reales de clientes, toda carga se envía desidentificada y
limitada a la pregunta científica. Se excluyen
identificadores de empresa, marca, producto o proveedor. Las proporciones
completas de la fórmula y la secuencia íntegra del proceso permanecen en el
expediente privado, incluso si se retiran los nombres. Este límite también se
aplica al conjunto de llamadas de una misma tarea.

| Tarea | Qué puede salir del servidor privado en la v1 |
| --- | --- |
| Buscar literatura o verificar una cita | Término científico general, operación aislada, intervalo necesario para la comparación o identificador de una publicación pública. |
| Consultar una ontología o generar vectores con un proveedor externo | Términos generales y definiciones públicas. La propuesta original y su contexto de producto se conservan en privado. |
| Investigar una estimación, un mecanismo, una mejora o un atributo | Pregunta acotada a la operación o compuesto y a las condiciones generales imprescindibles, con fuentes públicas. La aplicación al producto y su revisión se completan en DatosCol. |
| Calcular composición, priorizar con datos del negocio o preparar la ficha | El cálculo y la preparación del documento se realizan en el servidor privado. Una duda bibliográfica puede convertirse en una consulta acotada de las anteriores. |

Si para responder hiciera falta revelar una combinación que permita reconstruir
la receta o el proceso, la tarea pasa a revisión interna. La propuesta de
telemetría tiene fines y permisos de acceso propios.

### 3.11 Contenido de la ficha para distribuidores

DatosCol aprueba en la cola de revisión el texto de cada afirmación y sus
leyendas. La ficha combina en el mismo bloque la **procedencia** del dato
(por ejemplo, estimación bibliográfica o medición del lote), la **certeza**
registrada y las **condiciones aplicables** (ensayo pendiente, etapa aproximada
o limitación concreta del cribado). Pedir un ensayo conserva la certeza previa.
Las aseveraciones descartadas quedan fuera de las fichas vigentes.

Por ejemplo, para una estimación con certeza probable y un ensayo solicitado,
el bloque diría «Contenido estimado a partir de bibliografía. Certeza probable.
Análisis del lote pendiente». La plantilla conserva todas las leyendas al
aplicar la marca del cliente. Para comunicar un resultado se exige evidencia
aplicable al candidato y a la versión y la aprobación del texto para ese uso.
La ficha identifica la versión del producto, la revisión aprobada y la fecha.

---

### 3.12 Asesor de procesos INVIMA

ARANEA guía al dueño sobre el trámite regulatorio de su producto ante el
INVIMA, sin sustituir la firma formal (§3.7). A partir de la categoría del
producto y de sus atributos/declaraciones, el asesor:

1. **Requisitos aplicables:** lista las `NormaAplicable` del acervo que
   condicionan el producto y cada declaración (artículo, condición, umbral,
tarifa), con su fuente y vigencia.
2. **Ruta del trámite:** según la categoría de alimento o bebida y el nivel de
   riesgo, indica la vía que corresponde (registro, notificación o permiso
   sanitario), los pasos del proceso y los documentos que exige cada etapa.
   La ruta se apoya en el acervo y en investigación acotada con citas
   verificadas; no inventa requisitos.
3. **Pendientes por candidato:** cada atributo/declaración muestra qué falta
   para poder comunicarse (medición, cribado, revisión normativa) y qué paso
   del trámite lo destraba.
4. **Remisión a aliados:** cuando se requiere revisión o firma formal, remite
   al cliente con los especialistas regulatorios aliados de DatosCol, con el
   expediente y los requisitos ya reunidos.

El asesor es orientación, no asesoría legal; DatosCol valida la ruta antes de
mostrarla al dueño, y la firma formal ante el INVIMA queda con los aliados.
Toda afirmación normativa lleva procedencia y certeza, y una norma no
verificada no se presenta como aplicable.

## 4. Arquitectura

### 4.1 Stack

| Pieza | Elección | Motivo |
| --- | --- | --- |
| Infraestructura | **Servidor privado en Hetzner** con **Coolify** | Control completo del portal, PostgreSQL, trabajador y Metabase OSS en infraestructura dedicada; Coolify gestiona el despliegue, TLS y los respaldos, con entornos de staging y producción separados |
| Aplicación | **Django**, monolito modular | Trae autenticación, migraciones, formularios y back office; el trabajo es formularios, registros e informes |
| Interfaz | **HTMX** | Interactividad sin una aplicación de JavaScript aparte |
| Base de datos | **PostgreSQL** con **pgvector** | Única fuente de verdad: datos, ontología, vectores y cola de trabajos |
| Analítica interna | **Metabase Open Source Edition**, autoalojado (desde la primera entrega) | DatosCol consulta el uso de ARANEA, el reuso del acervo, los tiempos de revisión y el costo por diagnóstico aprobado mediante [vistas de PostgreSQL de solo lectura](./telemetria.md#paneles-internos-con-metabase) |
| Agentes e inferencia | **Pydantic AI** vía **API de NaN.builders** | Marco de código abierto con salidas validadas y cambio de modelo por configuración; las cargas se desidentifican antes de usar datos de clientes (§3.10) |
| Notificaciones | **Correo transaccional** | Avisos desde la primera entrega para cola de revisión, informes publicados e invalidaciones obligatorias |
| Grafo de ontología | **Cytoscape.js**, en una entrega posterior | Exploración visual cuando el volumen de conceptos lo justifique |
| PDF | **WeasyPrint** | Ya es la herramienta de casa para documentos de cliente |
| Pagos | **Wompi** | Pasarela colombiana; al final del desarrollo |

Se descartó Rails —el stack del portal— porque Django deja casi resuelto el back
office interno y porque el trabajo científico ya está en Python. Se descartaron
FastAPI y similares porque habría que ensamblar a mano lo que Django incluye y
no hay interfaz React ni muchas conexiones en vivo que lo justifiquen. Se
descartaron los productos de agentes alojados por un proveedor por la exigencia
de control de la arquitectura y de independencia de proveedor.

### 4.2 El agente de investigación

Requisito: marcos de código abierto, control total de la arquitectura y cambio
de modelo o pasarela por configuración (previsto inicialmente mediante la API de
NaN.builders, con cargas desidentificadas según §3.10).

| Salida | Insumos y método | Qué debe comprobar DatosCol |
| --- | --- | --- |
| Estimación de maquila | Por cada parámetro del borrador, ofrecer un rango aprobado aplicable o investigar según §3.4 | En una estimación nueva, revisar la fuente, los límites de aplicación y la marca de aproximación antes de ofrecer el valor al dueño |
| Diagnóstico | Versión congelada y operaciones. El agente compara la literatura y propone una interpretación del proceso | Pasaje que respalda cada comparación y aplicabilidad al producto |
| Composición | Cantidades y transformaciones. Reglas para el cálculo rutinario e investigación para supuestos que dependen del proceso | Unidades, supuestos, procedencia y certeza heredada |
| Mejoras | Diagnóstico publicado y restricciones del proceso. El agente propone opciones que se ordenan según criterios explícitos | Beneficio esperado, riesgo y cómo comprobarlo |
| Atributos y declaraciones | Composición publicada y reglas del acervo para seleccionar candidatos y ordenar por pertinencia. La investigación apoya hipótesis mecanísticas. Cada candidato indica si requiere cribado, medición o revisión normativa | Evidencia disponible, requisitos pendientes y redacción que permite ese respaldo |
| Ficha | Selección de texto aprobado y evidencia vigente mediante una plantilla | Correspondencia entre afirmación, versión y evidencia según §3.11 |

Cuatro decisiones aprobadas:

1. **Herramientas de búsqueda propias**, no la búsqueda integrada de un
   proveedor: búsqueda web (**Tavily**), lector de páginas y los índices académicos abiertos
   (OpenAlex, Europe PMC, Crossref).
2. **Comprobación de referencias que no es IA**: cada cita se confirma contra
   Crossref o PubMed cuando lleva DOI o PMID. Para documentos oficiales se
   conserva el identificador o enlace de la publicación y su edición. La cola
   muestra al revisor el pasaje o tabla, su localización y la aseveración.
   Si falta el respaldo, queda pendiente o se retira la aseveración. En MANATA
   hubo cuatro episodios de DOI y autores inventados.
3. **Trabajador en segundo plano con pasos reanudables**: una corrida se divide
   en pasos guardados (plan, búsqueda por operación, síntesis, verificación) para
   que un reinicio no pierda el trabajo. Cada intento conserva estado, entradas
   y salidas recuperables en el expediente privado, versiones de modelo,
   instrucciones y ontología, duración, consumo y costo. Un cambio de entrada
   obliga a repetir los pasos dependientes. La cola vive en PostgreSQL.
4. **Código de agentes que no toca la base de datos**: paquete de Python
   independiente. Django le entrega el contexto autorizado para cada tarea
   según §3.10 y guarda el resultado en el expediente privado. Así se puede
   probar y reemplazar.

Las comparaciones de modelos usan los mismos casos y criterios de revisión.
El costo por diagnóstico aprobado incluye los intentos y el trabajo de DatosCol.

### 4.3 Módulos

| Módulo | Contenido |
| --- | --- |
| `cuentas` | Empresas, usuarios, aprobación de registro, notificaciones por correo |
| `productos` | Producto, versión, ingredientes, operaciones, parámetros |
| `ontologia` | Metamodelo, conceptos, relaciones, propuestas, versiones, taller |
| `informes` | Informes, estados, cola de revisión, anclaje a versión de ontología |
| `investigacion` | Agentes, herramientas de búsqueda, verificación de citas |
| `cribado` | Exportación del paquete e importación de resultados |
| `validacion` | Muestras, lotes, laboratorios, informes analíticos |
| `evidencia` | Ficha en PDF con la marca del cliente |
| `cobro` | Wompi, productos activos por período (al final) |

Los registros estables del negocio (empresa, producto, versión, ejecución,
revisión, muestra y decisión) tendrán modelos de aplicación. El acervo tendrá
registros estructurados para compuestos, dianas, controles, referencias y
normas. DatosCol mantendrá el vocabulario mediante conceptos, sinónimos,
relaciones, propuestas y versiones editables como datos. Cada registro
científico enlazará los conceptos y fuentes que utilice. La adopción de LinkML
queda sujeta a identificar un consumidor concreto de sus esquemas o
exportaciones.

### 4.4 Acervo guardado frente a investigación por producto

| Acervo reutilizable con fuente y versión | Resultado específico del producto según el método de §4.2 |
| --- | --- |
| Panel de dianas con estructura, caja y control de redocking | Comparación internacional de cada operación |
| Biblioteca de compuestos con estructuras verificadas y exclusiones | Juicio mecanístico de este proceso |
| Normas, artículos, condiciones y tarifas del INVIMA | Composición estimada de esta versión |
| Referencias comprobadas con su cita | Opciones de mejora para esta planta |
| Parámetros y reglas de lectura del cribado | Priorización de atributos para este interlocutor |
| Patrones de transformación por tipo de operación | |

La proporción importa para el costo: en MANATA el juicio experto fue cerca de la
mitad del esfuerzo (171 de 337 horas equivalentes) y la verificación contra bases
públicas apenas el 13 %. Lo segundo debe volverse dato guardado y comprobación
automática.

---

## 5. Orden de trabajo propuesto

| # | Entrega | Estado |
| --- | --- | --- |
| 1 | Plan, ontología y propuesta de telemetría | Borradores para revisión |
| 2 | Catálogo del acervo con procedencia, condiciones de uso y vigencia. Selección de casos y respuestas esperadas | Pendiente de definición |
| 3 | Requisitos, historias, estados, permisos y criterios de aceptación. Acordar también qué medir en los pilotos | Pendiente de definición |
| 4 | Modelo conceptual y contratos de entrada y salida derivados de esos flujos | Pendiente de definición |
| 5 | Revisión del alcance, del uso de datos y de las pruebas de aceptación por el responsable del proyecto | Autorizado el 23 de diciembre de 2026 iniciar por una plataforma mínima; el resto de la definición se completa antes de cada fase |
| 6 | Prototipo acotado de investigación y verificación de citas. Comparar respaldo, correcciones, tiempo y costo con los casos acordados | Después de la aprobación |
| 7 | Primer recorrido común desde alta de producto hasta diagnóstico revisado. Luego ampliar hasta decisiones, validación cuando aplique y ficha para distribución | Después de la aprobación |

**Aceptación del primer recorrido.** La referencia del primer producto de una
empresa nueva es la literatura científica: cada afirmación del diagnóstico
debe quedar respaldada por una fuente verificada, y DatosCol comprueba que el
pasaje respalda la afirmación. Nadie redacta de antemano un diagnóstico
experto. Un segundo producto de perfil
distinto repite la prueba: los análisis de MANATA y KAMBV si su material vuelve
a estar disponible, o bien otra empresa nueva. DatosCol debe poder
registrar una operación nueva mediante el taller
y publicar su diagnóstico sin cambios de código. Al menos un recorrido llegará
a su resultado sin solicitar cribado molecular. El banco mantendrá estos casos
identificados como evaluación para distinguirlos del uso de clientes.

**Aceptación transversal.** Con dos empresas, comprobar que la segunda puede
usar un concepto certificado sin recuperar datos privados de la primera
mediante búsqueda, propuestas o exportación. Simular un fallo de investigación,
una devolución del revisor y una invalidación posterior a la publicación.
Verificar en cada caso el estado visible al dueño y qué documento puede descargar.

### 5.1 Casos de aceptación en papel

| Caso | Resultado esperado |
| --- | --- |
| Una versión completa la cantidad de un ingrediente añadido después de la etapa evaluada. La comparación de esa etapa es independiente de él. Otra versión completa una concentración de esa etapa y queda fuera del intervalo estudiado. | En la primera se reutiliza la comparación con su origen documentado. En la segunda se reabren la comparación y sus conclusiones dependientes. Las conclusiones independientes siguen disponibles para la nueva revisión. |
| Faltan tiempos en dos etapas de secado. El acervo tiene un rango aprobado para el equipo y el producto de la primera. Para la segunda solo hay datos de un equipo distinto cuya comparabilidad se desconoce. | La primera recibe el rango como estimado con su fuente. La segunda pasa a investigación y revisión. Si se desconoce el equipo, se pide el dato antes de decidir. |
| Se necesita bibliografía para comparar una operación. El expediente contiene además las proporciones completas de una fórmula sin nombres comerciales. | Con el filtro de salida aplicado, puede salir una pregunta general sobre la operación y el intervalo pertinente. Las proporciones y la secuencia completa quedan en el servidor, también al considerar varias llamadas juntas. Si la pregunta exige revelarlas, la resuelve DatosCol internamente. |
| Se prepara una ficha con una estimación bibliográfica de certeza probable y se ha solicitado medir el lote. | La ficha con marca conserva las tres indicaciones en el mismo bloque según §3.11. El ensayo solo puede dar lugar a una nueva redacción tras revisar el resultado correspondiente al lote y a la versión. |
| Un diagnóstico combina una consulta al acervo sin agente, investigación con reintento y una resolución mixta. | Cada elemento cuenta una vez en su tipo. Cada intento real conserva su costo. Los conteos y el denominador deben coincidir con el [ejemplo de telemetría](./telemetria.md#cómo-contar-el-reuso-del-acervo). |
| Se invalida una ficha 15 días después de cancelar, otra a los 45 días y una tercera tras un borrado anticipado ya ejecutado. | A los 15 días el dueño ve la retirada en el portal y recibe el correo. A los 45 puede acusar recibo por correo con el portal cerrado. Tras el borrado solo queda la invalidación general de la fuente, sin vínculo para un aviso individual. |

---

## 6. Decisiones

Las decisiones abiertas se cerraron el 23 de diciembre de 2026. Ese mismo día
el responsable del proyecto autorizó iniciar el código por una plataforma
mínima (empresa, producto, fórmula y proceso) y dejó el resto de la definición
para justo antes de la fase que la necesite.

### 6.1 Del producto

1. **Tramos de tarifa.** Se definen después de medir el costo por diagnóstico
   aprobado con clientes reales y contrastarlo con los pilotos. Hasta entonces
   no se publican importes; el modelo vigente es el de §3.6.
2. **Medición del servicio.** Aprobada según la [propuesta de telemetría](./telemetria.md):
   los seis indicadores, sujetos al recorrido en papel con los revisores; ventana
   de observación de 30 días; tarifa interna de 90 000 COP por hora de revisión;
   mínimo de 3 empresas por desglose; conservación de 12 meses para la medición
   operativa y sin límite para los agregados de producto; revisión mensual a
   cargo de quien administra DatosCol.
3. **Casos de referencia.** La definición empieza con una empresa y un producto
   nuevos. La referencia es la literatura que ARANEA encuentre, con citas que
   DatosCol comprueba; los análisis previos de MANATA y KAMBV quedan como
   referencia opcional.

### 6.2 Técnicas

1. **Modelos por defecto (LLM y embeddings).** Se eligen en el benchmark con los
   casos de evaluación. Entran todos los modelos útiles del catálogo de
   NaN.builders, incluidos los servidos por proveedores externos.
2. **Pasarela de inferencia.** API de NaN.builders. Sus modelos se usan a
   criterio del responsable del proyecto, sin exigir confirmación de retención
   a la pasarela ni a sus proveedores; el control sobre lo que sale del servidor
   es la desidentización de §3.10. La búsqueda web se rige por la misma regla.
3. **Despliegue.** Servidor privado en Hetzner gestionado con **Coolify**, con
   entornos de staging y producción separados.
4. **Búsqueda web.** **Tavily**, además de los índices académicos abiertos.
5. **Cola de trabajos.** **Procrastinate** sobre PostgreSQL.
