# ARANEA · Ontología dinámica

**Borrador 4 · 2 de diciembre de 2026 · documento interno de DatosCol**

Este documento define la ontología de ARANEA: el vocabulario con el que la
plataforma representa productos, procesos, compuestos, dianas, evidencia y
decisiones. Es el documento del que dependen los modelos de datos, los esquemas
de salida de los agentes y la ficha en PDF. Se escribe antes del código.

La ontología es **dinámica**: crece y se corrige con cada producto analizado, sin
que eso invalide lo ya entregado a un cliente.

---

## 1. Principios

1. **DatosCol mantiene el vocabulario como datos.** Puede añadir un tipo de
   operación, una relación científica o una familia de compuestos mediante una
   versión revisada de la ontología. El esquema estable sostiene esas ediciones.
2. **Nada se afirma sin procedencia.** Toda aseveración registra de dónde viene y
   con qué grado de certeza.
3. **Lo que se aprende se guarda una vez.** Una diana validada, una estructura
   verificada, una regla normativa o una referencia comprobada se registran en el
   acervo común y no se vuelven a investigar con agentes.
4. **El crecimiento pasa por revisión.** Los agentes *proponen* términos y
   relaciones; DatosCol los aprueba. Coincide con la compuerta de revisión que ya
   se definió para los informes.
5. **Lo entregado no cambia a espaldas del cliente.** Cada informe queda anclado a
   la versión de ontología con la que se produjo.

---

## 2. Tres niveles

| Nivel | Qué contiene | Quién lo cambia | Frecuencia |
| --- | --- | --- | --- |
| **Metamodelo** | Qué es una clase, una relación, un atributo, una aseveración, una procedencia. El esquema que sostiene todo lo demás. | Equipo de desarrollo, con migración | Casi nunca |
| **Ontología** | Las clases y relaciones concretas: *operación de horneado*, *polifenol*, *diana enzimática*, *declaración de contenido*. | DatosCol, a partir de propuestas de los agentes | Con cada producto |
| **Instancias** | Los datos de cada empresa: su producto, su fórmula, sus versiones, sus resultados. | El dueño del producto y los agentes | Permanente |

Separar el nivel 2 del nivel 1 es lo que hace la ontología dinámica. Separar el
nivel 3 del nivel 2 es lo que permite que el aprendizaje entre clientes se haga
con patrones generales y no con formulaciones ajenas.

Las tablas siguientes describen el dominio. Empresa, versión, ejecución,
revisión y muestra tienen un ciclo de vida estable en la aplicación. Un tipo de
operación o una familia es un concepto editable. Un compuesto de referencia o
un control de redocking reutilizable pertenece al acervo estructurado. La
afirmación de que ese compuesto está presente en un lote pertenece al expediente
privado y enlaza el registro común. El alcance inicial comprende alimentos y
bebidas de distintas empresas.

---

## 3. Clases

### 3.1 Producto y proceso

| Clase | Descripción | Atributos clave |
| --- | --- | --- |
| `Empresa` | La compañía suscrita. | nombre, categoría |
| `Producto` | Una referencia comercial. Las variedades que se venden en paralelo son productos distintos. | nombre, categoría de alimento o bebida, objetivo comercial |
| `Version` | Fórmula y proceso en borrador hasta que el dueño solicita el análisis. La evidencia se vincula a la versión congelada. | número, estado, fecha, versión de origen, cambios |
| `EjecucionAnalisis` | Análisis de una versión congelada o investigación de un parámetro de maquila del borrador que carece de rango aplicable. | versión de producto u operación en borrador, parámetro y condiciones evaluadas cuando corresponda, versión de ontología, tipo de análisis, estado, intentos |
| `RevisionInforme` | Redacción concreta que DatosCol puede devolver, aprobar o sustituir. | informe, ejecución de origen, revisión anterior, autor, decisión, motivo, fecha |
| `Ingrediente` | Materia prima declarada por el dueño. | nombre, cantidad, unidad, proveedor, es de maquila |
| `Operacion` | Un paso de la transformación. | tipo, orden, parámetros, ejecutada por tercero, datos aproximados |
| `TipoOperacion` | Clase de operación reconocida por la ontología: marinado, horneado, fermentación, empaque, nanoencapsulado. | nombre, efectos esperados, parámetros que la describen |
| `Parametro` | Una condición medible de una operación, como temperatura, tiempo, pH o concentración de sal. Cada rango del acervo declara en qué condiciones puede usarse. | nombre, unidad y, por rango, fuente, vigencia, condiciones de aplicación y aprobación |

Una operación cuyos parámetros no vienen del dueño sino de una estimación
bibliográfica se marca como **aproximada**. Las conclusiones que dependan de ella
heredan esa marca.

### 3.2 Química

| Clase | Descripción | Atributos clave |
| --- | --- | --- |
| `Compuesto` | Una molécula. | nombre, identificador PubChem, SMILES, masa, número de torsiones |
| `FamiliaCompuesto` | Agrupación química: polifenol, flavonoide, ácido fenólico, metilxantina. | nombre, criterio de pertenencia |
| `Estructura3D` | Estructura verificada de un compuesto, lista para cálculo. | fuente, método de obtención, estado de verificación |
| `OrigenCompuesto` | De dónde sale el compuesto en el producto: enzimas de la propia semilla, química térmica, insumo que ya lo trae, fermentación microbiana nativa. | nombre, condiciones necesarias |
| `TransformacionCompuesto` | Qué le hace una operación a un compuesto: se conserva, se pierde, se transforma, se concentra, se genera. | tipo, condiciones, compuesto de origen y destino |

`TransformacionCompuesto` es la clase que sostiene el diagnóstico: permite decir
si una molécula sobrevive al horno, y si no, descartarla antes de cribar.

### 3.3 Dianas y cribado

| Clase | Descripción | Atributos clave |
| --- | --- | --- |
| `Diana` | Proteína humana sobre la que podría actuar un compuesto. | nombre, función, compartimento donde actúa, motivo de elección |
| `EstructuraDiana` | Una estructura experimental de la diana. | código PDB, resolución, ligando cocristalizado, cofactores retirados |
| `CajaBusqueda` | Región de búsqueda definida para una estructura. | centro, lado, regla aplicada |
| `ControlRedocking` | Validación de la caja y del método para esa estructura. | RMSD, veredicto, si acierta en primera propuesta |
| `ParCribado` | Un cálculo compuesto × estructura. | puntuación, función de puntuación, semilla, exhaustividad, estado |
| `MetodoCribado` | Parámetros y reglas de lectura de una campaña. | software y versión, funciones de puntuación, criterio de empate, lectura por estratos de masa |
| `MotivoExclusion` | Por qué se descartó un compuesto o una diana. | tipo, explicación |

El veredicto de `ControlRedocking` tiene tres valores, según lo observado en
KAMBV: **acierta en primera propuesta**, **encuentra la posición pero no la
puntúa primera**, **no la reproduce**. El valor intermedio limita lo que se puede
afirmar: se puede decir que la molécula llega al sitio, no en qué orden llega
mejor. La ontología debe obligar a ese matiz, no dejarlo al redactor.

### 3.4 Evidencia, declaraciones y decisiones

| Clase | Descripción | Atributos clave |
| --- | --- | --- |
| `Aseveracion` | Unidad mínima de conocimiento: un sujeto, una relación, un objeto. | procedencia, certeza, versión, datos y supuestos de los que depende, aseveraciones de apoyo, controles, fuente y pasaje de respaldo cuando corresponda |
| `Referencia` | Publicación científica u oficial identificable. | DOI, PMID o identificador oficial según corresponda, edición, cita y estado de verificación |
| `ResultadoAnalitico` | Medición de laboratorio. | analito, valor, unidad, método, lote, laboratorio |
| `Muestra` | Material enviado a laboratorio. | lote, versión, fecha de envío |
| `Laboratorio` | Prestador del ensayo. | nombre, alcance, métodos acreditados |
| `AtributoCandidato` | Atributo que el dueño podría comunicar. Cada candidato tiene su propia vía de evidencia. | nombre, interés comercial, plausibilidad, requisitos, soportes presentes y pendientes, costo de validación |
| `Declaracion` | Mensaje regulado que se aspira a usar. | texto, categoría, vía regulatoria, soportes, pendientes |
| `NormaAplicable` | Artículo o resolución que condiciona una declaración. | norma, artículo, condición, umbral |
| `Hipotesis` | Pregunta abierta sobre el producto. | enunciado, estado, qué evidencia la cerraría |
| `Decision` | Lo que el dueño resolvió hacer. | tipo, fecha, regla de rango, resultado |
| `OpcionMejora` | Cambio de proceso o formulación propuesto. | descripción, beneficio esperado, riesgo, cómo se comprobaría |

---

## 4. Procedencia y certeza

Toda `Aseveracion` lleva dos campos obligatorios.

**Procedencia**, de dónde viene el dato:

| Valor | Significado |
| --- | --- |
| `declarada` | La aportó la empresa |
| `bibliografica` | Viene de una referencia comprobada |
| `calculada` | Resultado de un cálculo propio, incluido el cribado |
| `estimada` | Aproximación hecha por ARANEA ante un dato ausente |
| `medida` | Resultado analítico del producto del cliente |

**Certeza**, cuánto se puede sostener:

| Valor | Uso |
| --- | --- |
| `confirmada` | Hay medición o fuente directa sobre este producto |
| `probable` | Fuente sólida sobre un caso comparable |
| `plausible` | Mecanismo razonable, sin comprobación |
| `hipotesis` | Pregunta abierta |
| `descartada` | Se cerró, con motivo registrado |

Regla de herencia: una aseveración no puede tener más certeza que la menor de
aquellas en que se apoya. Una conclusión que cuelga de una operación aproximada
no llega a `confirmada`.

La ficha traduce procedencia y certeza a texto junto con el estado del ensayo
del candidato y las limitaciones del control aplicable. Una estimación puede
ser probable y tener un ensayo pendiente a la vez. La relación entre estos
campos y el texto que se distribuye figura en el [plan, §3.11](./plan-desarrollo.md#311-contenido-de-la-ficha-para-distribuidores).

---

## 5. Las tres capas de revisión

Cada aseveración registra los controles que le corresponden. Para cada capa
se consigna **pendiente**, **verificada**, **observada** o **no aplica** con
motivo. Por ejemplo, la lectura de una medición de contenido en un lote
requiere comprobar muestra, método y unidad, y puede prescindir de control
estructural. Un control pendiente limita lo que puede publicarse sobre ese atributo.

| Capa | Qué comprueba | Cómo |
| --- | --- | --- |
| **Bibliográfica** | Identidad de la publicación y respaldo de la afirmación concreta. | La comprobación automática identifica la fuente. Para cada aseveración el revisor registra el pasaje o tabla, su ubicación y si respalda la interpretación en estas condiciones. |
| **Estructural** | Que la molécula y la diana tengan la forma y el encaje que se afirma. | Estructura verificada, caja validada, control de redocking |
| **Mecanística** | Que la reacción ocurra en este producto y no en otra parte. | Juicio experto sobre origen del compuesto, condiciones de la operación y compartimento de la diana |

La capa mecanística es la que atrapó el error de la valerolactona, que se forma
en el colon humano y no en el producto. Es también la más costosa en juicio
experto, y por eso la que más conviene apoyar con patrones guardados.

---

## 6. Cómo crece la ontología

### 6.1 Ciclo de propuesta

1. Un agente, al analizar un producto, encuentra un término que no reconoce: un
   tipo de operación, una familia de compuestos, un origen, una vía regulatoria.
2. Antes de proponer nada, lo busca **por significado** en la ontología y en las
   ontologías públicas (véase 6.5). Si encuentra un concepto equivalente, usa
   ese y registra el término como posible sinónimo.
3. Si no hay equivalente, registra una **propuesta** con el término, la
   definición que sugiere, el producto donde apareció, la evidencia que la
   respalda y los conceptos más cercanos que encontró.
4. La propuesta no entra en uso: el informe se emite con el vocabulario vigente y
   el término nuevo queda como texto libre marcado.
5. DatosCol revisa la propuesta en el taller de ontología (sección 7) y decide:
   **aceptar** como clase nueva, **fusionar** con una existente registrando el
   término como sinónimo, **rechazar** con motivo, o **dejar pendiente**.
6. Antes de certificar, la versión candidata pasa las **preguntas de
   competencia** (véase 6.6).
7. Al aceptarse, la ontología pasa a una versión nueva.

### 6.2 Sinónimos y fusiones

Los sinónimos son parte de la ontología, no ruido. Un mismo concepto llega
nombrado de muchas formas según la fuente, el idioma y el sector. Cada concepto
usa el **español como nombre principal** en la plataforma y guarda el **término
canónico en inglés como sinónimo** junto con sus identificadores externos.
Registrar `sinónimo_de` permite que el agente reconozca el concepto la próxima
vez sin proponerlo de nuevo, y que una búsqueda recupere lo escrito con otro
nombre.

Cuando dos aseveraciones hablan de lo mismo, el sistema clasifica la relación
entre ellas antes de guardarlas: **igual** (se funden), **refina** (la nueva
precisa a la anterior, que se conserva como historia), o **contradice** (ambas
se conservan y la contradicción queda abierta para revisión humana). Una
contradicción nunca se resuelve en silencio.

### 6.3 Promoción por recurrencia

Un término propuesto una sola vez no justifica una clase. La propuesta acumula
las veces que aparece y en cuántos productos distintos. Al cruzar el umbral
acordado para la v1 (**tres apariciones en dos productos**) se marca como
candidata prioritaria a revisión. Así la ontología se moldea por lo que el
trabajo real exige y no por el entusiasmo de un solo análisis.

### 6.4 Versionado y reevaluación

- Cada cambio aceptado produce una **versión de ontología** con fecha y registro
  de qué cambió y por qué.
- Cada informe queda anclado a la versión con la que se produjo. Un informe
  entregado no se reescribe.
- Al derivar una versión de producto, cada conclusión reutilizada conserva el
  enlace a la aseveración y revisión originales y el fundamento de su
  aplicabilidad en la nueva versión. Una dependencia modificada o incierta
  obliga a reevaluar la conclusión afectada y las que se apoyan en ella.
- Cuando una versión nueva afecta aseveraciones existentes, se genera una
  **lista de reevaluación**: qué productos tienen conclusiones que convendría
  revisar. El dueño decide si quiere actualizarlas; si lo hace, se produce un
  informe nuevo sobre la versión vigente de su producto.
- Si un cambio **invalida** algo afirmado antes —una referencia que resulta no
  decir lo que se le atribuía, una diana cuyo control de redocking se revisa—
  la aseveración pasa a `descartada` con motivo. Se rastrean también los
  expedientes que reutilizaron esa conclusión. DatosCol suspende la descarga
  de las fichas afectadas y registra los avisos y su seguimiento según el
  estado de la cuenta y la conservación del expediente. Véanse las reglas de
  [cancelación y borrado](./plan-desarrollo.md#35-cuentas-permisos-y-cancelación).

### 6.5 Búsqueda por significado y fuentes externas

Cada concepto y cada sinónimo guarda una representación vectorial en la misma
base de datos (extensión pgvector de PostgreSQL). Eso permite encontrar
«tostado» cuando el concepto se llama «horneado en seco», o «quercetina» escrita
de tres formas, sin depender de que el nombre coincida.

La búsqueda usa términos generales y conserva localmente los resultados
públicos con su fuente, identificador, fecha y versión cuando esté disponible.
Si una fuente está caída, el revisor puede usar la copia identificada o dejar
la correspondencia pendiente. Las fuentes previstas incluyen ontologías
consultables en el Ontology Lookup Service del EBI y bases especializadas.

| Fuente | Qué aporta |
| --- | --- |
| FoodOn | Alimentos e ingredientes |
| ChEBI | Compuestos químicos y sus familias, con enlace a PubChem |
| PO2 | Procesos de transformación de alimentos y sus observaciones |
| UniProt y PDB | Proteínas diana y sus estructuras |

Un concepto de ARANEA que corresponde a uno público guarda el identificador
externo. El enlace a fuentes externas (`ChEBI`, `FoodOn`, `PO2`) es **opcional**
(recomendado cuando exista correspondencia). Para la v1 no se requiere
razonamiento formal en OWL o SKOS: el esquema en base de datos conserva los
identificadores y relaciones necesarios para permitir esa exportación cuando
haga falta.

Las representaciones vectoriales se generan con el modelo configurado por
DatosCol. Si se cambia de modelo, se regeneran todas: dos modelos distintos no
producen vectores comparables. El tamaño del vector no se fija en el código.

### 6.6 Preguntas de competencia

Una ontología vale por las preguntas que permite responder. Antes de certificar
una versión nueva se ejecuta un banco de **preguntas de competencia** tomadas del
trabajo real, por ejemplo:

- ¿Qué compuestos del maní sobreviven al horneado a 150 °C durante 50 minutos?
- ¿Qué dianas pasaron el control de redocking en primera propuesta?
- ¿Qué declaraciones de contenido exigen análisis bromatológico ante el INVIMA?
- ¿Qué conclusiones de este producto dependen de una operación aproximada?
- ¿Qué compuestos se descartaron por formarse fuera del producto?

Cada pregunta tiene una respuesta esperada, fijada a partir de MANATA y KAMBV.
Si una versión candidata deja de responder alguna, no se certifica hasta
corregirla. El banco crece con cada producto, igual que la ontología.

### 6.7 Qué no cruza entre clientes

La ontología y el acervo (nivel 2) son de uso interno de DatosCol y no
contienen datos privados de clientes (nivel 3), por lo que su actualización no
depende de un consentimiento de reuso por empresa. El conocimiento que se
incorpora al acervo comprende tipos de operación, familias de compuestos,
transformaciones típicas, dianas validadas, estructuras verificadas, normas,
referencias comprobadas y patrones mecanísticos. Nunca cruzan fórmulas,
cantidades, proveedores, resultados analíticos ni decisiones comerciales de una
empresa.

DatosCol conserva bajo el acceso de la empresa la propuesta original, el
producto donde surgió y su evidencia privada. Al promover el concepto, solo se
publican la definición general, las relaciones y las fuentes autorizadas para
el acervo. Los indicadores agregados de uso se rigen por la [propuesta de
telemetría](./telemetria.md). La frecuencia de uso puede señalar un concepto
para revisión. La certificación y la certeza requieren evidencia científica.

---

## 7. Taller de ontología: la interfaz gráfica

Sección de ARANEA reservada a DatosCol. La primera entrega permite trabajar
desde listas y fichas, resolver propuestas y contradicciones, evaluar las
preguntas de competencia y certificar versiones. La exploración visual del grafo
corresponde a una ampliación posterior.

### 7.1 Vistas

| Vista | Para qué sirve |
| --- | --- |
| **Grafo (posterior)** | Ver conceptos como nodos y relaciones como aristas. Filtrar por tipo, certeza o producto dentro de los permisos del revisor. Expandir los vecinos de un nodo con un clic. |
| **Jerarquía** | Recorrer el árbol de clases: polifenol → flavonoide → quercetina. Útil para ver dónde encaja algo nuevo. |
| **Ficha de concepto** | Definición, sinónimos, padres e hijos, relaciones, identificadores externos (ChEBI, FoodOn, PO2), estado de certificación, historia de cambios y productos que lo usan. |
| **Propuestas** | Cola de términos propuestos por los agentes, con su evidencia, su número de apariciones y los conceptos más parecidos encontrados. |
| **Contradicciones** | Pares de aseveraciones que se contradicen, pendientes de decisión. |
| **Versiones** | Lista de versiones y diferencias entre dos de ellas: qué se añadió, fusionó, renombró o retiró. |
| **Preguntas de competencia** | El banco de preguntas, su respuesta esperada y el resultado contra la versión candidata. |

### 7.2 Acciones de refinamiento

Desde las listas o la ficha (y desde el grafo en una entrega posterior), DatosCol puede:

- crear un concepto o una relación;
- editar definición y sinónimos;
- mover un concepto a otro padre;
- fusionar dos conceptos en uno;
- enlazar un concepto con su equivalente en una ontología pública;
- aceptar, fusionar o rechazar una propuesta;
- resolver una contradicción;
- certificar un concepto o una versión.

### 7.3 Reglas que la interfaz hace cumplir

- **Toda edición manual entra en una versión candidata**, igual que una
  propuesta de agente. No hay cambios directos sobre la versión vigente.
- **Nada se borra.** Un concepto que deja de usarse se **retira**: sigue
  existiendo para los informes anclados a versiones anteriores.
- **Antes de confirmar un cambio se muestra su impacto:** cuántas aseveraciones y
  qué productos quedarían afectados, y si alguna pregunta de competencia deja de
  responderse.
- **Cada cambio registra quién, cuándo y por qué.**
- **Certificación diferenciada:** un solo revisor de DatosCol puede certificar
  cambios rutinarios (operaciones, compuestos, sinónimos y relaciones
  generales); los cambios en dianas (`Diana`, `ControlRedocking`) y en normas
  regulatorias (`NormaAplicable`, INVIMA) exigen segunda revisión antes de
  certificar la versión.

### 7.4 Tecnología

La página se construye con Django y HTMX como el resto de la aplicación. El
grafo es la única pieza que necesita una biblioteca de JavaScript; la
recomendación es **Cytoscape.js**, de código abierto y pensada para explorar
redes con filtros y diseños automáticos. Las ediciones no se hacen arrastrando
en el grafo sino en formularios de la ficha lateral: el grafo sirve para
encontrar y seleccionar, el formulario para cambiar con control.

---

## 8. Qué se guarda y qué se investiga

| Acervo reutilizable | Resultado por producto según las reglas, el cálculo y la investigación definidos en el [plan, §4.2](./plan-desarrollo.md) |
| --- | --- |
| Panel de dianas con estructura, caja y control de redocking | Comparación internacional de cada operación del cliente |
| Biblioteca de compuestos con estructuras verificadas y exclusiones | Juicio mecanístico sobre este proceso concreto |
| Normas, artículos, condiciones y tarifas regulatorias | Composición estimada de esta versión del producto |
| Referencias comprobadas con su cita construida | Opciones de mejora para esta planta y estos equipos |
| Parámetros y reglas de lectura del método de cribado | Priorización de atributos para este interlocutor comercial |
| Patrones de transformación por tipo de operación | |

La proporción importa para el costo: en MANATA el juicio experto fue cerca de la
mitad del esfuerzo y la verificación contra bases públicas apenas la octava
parte. Lo segundo debe volverse dato guardado y comprobación automática; lo
primero es donde el agente aporta y donde la revisión humana sigue siendo
necesaria.

---

## 9. Decisiones abiertas

Sin decisiones abiertas bloqueantes para la v1: el umbral de promoción (tres
apariciones en dos productos), los enlaces externos opcionales, el aplazamiento
de OWL/SKOS, la convención de idioma (español principal con canónico en inglés
como sinónimo), los avisos obligatorios por correo y la certificación
diferenciada quedaron incorporados en las secciones 6 y 7.
