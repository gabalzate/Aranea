# ARANEA · Arquitectura

Este documento resume la arquitectura **implementada** y señala dónde el código
actual todavía difiere del diseño completo. La definición funcional está en el
[plan de desarrollo](./plan-desarrollo.md), las unidades y dependencias en el
[plan de trabajo](./plan-trabajo.md), y el vocabulario científico en
[ontologia.md](./ontologia.md).

## 1. Visión general

ARANEA es un **monolito modular Django** con plantillas de servidor y HTMX. Un
solo proyecto (`aranea`) contiene las aplicaciones de negocio; no hay una API
React, microservicios ni un trabajador asíncrono. PostgreSQL con pgvector es la
fuente de verdad para expedientes, ontología, vectores y telemetría.

La investigación científica vive en `investigacion`, un paquete Python **sin
Django y sin acceso a la base de datos**. Django construye el contexto
autorizado, aplica el límite de salida y persiste los resultados. Pydantic AI
usa la API compatible con OpenAI de NaN.builders; las búsquedas académicas y la
verificación de citas tienen clientes propios.

```mermaid
flowchart TB
    Owner[Dueño del producto]
    Staff[DatosCol]
    Owner --> UI[Django + HTMX]
    Staff --> UI

    subgraph Domain[Monolito modular]
        UI --> Accounts[cuentas]
        UI --> Products[productos]
        UI --> Reports[informes]
        Reports --> Science[composicion · atributos · decisiones]
        Science --> Validation[cribado · validacion]
        Reports --> Evidence[evidencia]
        UI --> Ontology[ontologia]
        Reports --> Telemetry[telemetria]
    end

    Accounts --> DB[(PostgreSQL + pgvector)]
    Products --> DB
    Reports --> DB
    Science --> DB
    Validation --> DB
    Evidence --> DB
    Ontology --> DB
    Telemetry --> DB

    Reports --> Research[investigacion]
    Science --> Research
    Ontology --> Research
    Research --> NaN["NaN.builders<br/>inferencia y embeddings"]
    Research --> Literature["OpenAlex · Crossref<br/>Europe PMC · PubMed"]
    Evidence --> PDF[WeasyPrint]
    Telemetry -. conexión en servidor pendiente .-> Metabase[Metabase OSS]
```

Las órdenes científicas se ejecutan hoy como comandos de administración en
primer plano. Los artefactos de despliegue definen web, PostgreSQL, Metabase y
Caddy, pero el servidor Hetzner/Coolify todavía no está aprovisionado; véase
[../deploy/README.md](../deploy/README.md).

## 2. Modelo de datos en tres niveles

Los tres niveles son una separación conceptual y de gobierno, no tres bases de
datos distintas.

| Nivel | Implementación | Quién lo cambia | Ejemplos |
| --- | --- | --- | --- |
| **1 · Metamodelo** | Modelos Django, tipos, restricciones y migraciones que definen la estructura estable | Equipo de desarrollo, mediante código y migraciones | `Empresa`, `Producto`, `Version`, `EjecucionAnalisis`, `Aseveracion`, `RevisionInforme`, `Concepto`, `Relacion` |
| **2 · Ontología y acervo** | Registros compartidos y gobernados por DatosCol; conceptos y relaciones son datos editables por versiones | DatosCol, mediante propuestas, taller y certificación | Tipos de operación, compuestos y familias, transformaciones, dianas, controles de redocking, normas y referencias |
| **3 · Instancias privadas** | Expedientes de cada empresa, con `empresa` obligatoria en los modelos de cliente | Dueño, servicios de análisis y revisión de DatosCol | Fórmula, cantidades, proveedores, proceso, ejecuciones, aseveraciones, decisiones, muestras y resultados |

El nivel 2 reutiliza conocimiento científico general; no debe contener recetas,
cantidades, proveedores, resultados analíticos ni decisiones comerciales de un
cliente. Una empresa puede usar un concepto certificado sin obtener acceso a las
aseveraciones privadas de otra. La propuesta original y su contexto de producto
permanecen en el nivel 3.

Toda `Aseveracion` conserva **procedencia** (`declarada`, `bibliografica`,
`calculada`, `estimada` o `medida`) y **certeza** (`confirmada`, `probable`,
`plausible`, `hipotesis` o `descartada`). Las dependencias entre aseveraciones
permiten heredar la menor certeza, reutilizar conclusiones cuando sus supuestos
siguen vigentes y reabrir las afectadas en una versión derivada. La especificación
completa de estos campos y de las tres capas de revisión está en
[ontologia.md §§4–5](./ontologia.md#4-procedencia-y-certeza).

## 3. Aislamiento entre empresas

`Empresa` es el tenant y `cuentas.Usuario` tiene una clave foránea no nula a esa
empresa. Los modelos privados usan `TenantManager`; las vistas y servicios de
cliente consultan mediante:

```python
Model.objects.for_user(request.user)
```

`for_user()` filtra por la empresa del usuario, devuelve un conjunto vacío para
usuarios anónimos y limita también `create()`/`bulk_create()` cuando se parte de
un queryset ya acotado. Los modelos comprueban en `save()` que un hijo no se
vincule a un padre de otra empresa. Los identificadores de otra empresa no se
resuelven en las vistas de cliente, y las descargas de informes de laboratorio y
fichas usan rutas autenticadas y acotadas.

Este aislamiento se aplica **en la capa de aplicación**, no mediante PostgreSQL
Row Level Security. El código operador/superusuario puede trabajar
deliberadamente entre empresas para revisión y administración; las consultas
nuevas deben mantener la disciplina de `for_user()` y de validación de padres,
especialmente al usar actualizaciones masivas o SQL directo.

La ontología y el acervo compartidos no llevan tenant. Las métricas agregadas
excluyen evaluación/demo, protegen denominadores cero y aplican un mínimo de tres
empresas por desglose; los detalles y límites de la medición están en
[telemetria.md](./telemetria.md).

## 4. Pipeline de investigación y confianza

### 4.1 Frontera de salida

Antes de llamar a inferencia, Django entrega a `EgressFilter` el contexto privado
y una carga científica acotada. El filtro determinista puede:

- **permitir** una pregunta científica general;
- **redactar** identificadores de empresa, marca, producto o proveedor;
- **bloquear** la fórmula completa, la secuencia íntegra del proceso o una carga
  que queda sin contenido científico general;
- **escalar a revisión interna** cuando la respuesta exige contexto privado.

El seguimiento acumulado por tarea impide reconstruir proporciones o proceso a
través de varias llamadas. Solo las cargas permitidas o redactadas actualizan ese
seguimiento. Los cálculos de composición, la priorización comercial y la
preparación de la ficha permanecen en el servidor.

### 4.2 Búsqueda, inferencia y citas

1. `investigacion` formula preguntas y consulta OpenAlex, Crossref, Europe PMC y
   PubMed con clientes propios, metadatos estructurados, reintentos y backoff.
2. Pydantic AI produce salidas validadas con afirmaciones y **citas candidatas**.
   Un fallo de una fuente académica se registra y devuelve una lista vacía para
   que las demás fuentes puedan continuar; no convierte esa ausencia en respaldo.
3. `CitationVerifier`, sin IA, resuelve DOI contra Crossref y PMID contra PubMed o
   Europe PMC. Comprueba identificador, título y autores con metadatos
   autoritativos y reconstruye la referencia canónica.
4. Una resolución fallida queda `pending`; una discrepancia queda `mismatch`.
   Ninguna de las dos se transforma en cita verificada. La recuperación de pasaje
   acompaña a la aseveración cuando está disponible.
5. Django guarda las aseveraciones con procedencia, certeza, fuente y dependencias.
   La verificación automática acredita identidad y metadatos de la publicación;
   **DatosCol sigue comprobando que el pasaje respalda la afirmación y sus
   condiciones de aplicación** antes de publicar.

La clave de NaN se carga en tiempo de ejecución desde entorno o `.env`, se excluye
de la representación de configuración y no debe registrarse en logs.

### 4.3 Reanudación

Hay dos mecanismos complementarios:

- `ResearchRunner` divide una investigación en **plan → búsqueda → síntesis →
  verificación**. Guarda checkpoints JSON con entradas, salidas, estado, modelo,
  versión de instrucciones, duración, tokens y costo cuando existen. Reutiliza un
  paso válido e invalida los dependientes si cambia una entrada.
- La ejecución Django de diagnóstico conserva en PostgreSQL las aseveraciones por
  operación. Si una llamada falla, registra paso y causa; al reintentar salta las
  operaciones ya resueltas y continúa desde la última válida.

Los checkpoints de `ResearchRunner` son archivos, no una cola PostgreSQL. No hay
Procrastinate ni un worker que programe o reintente estos trabajos.

## 5. Gobierno de la ontología

La ontología dinámica evita convertir cada término nuevo en una migración:

1. Antes de proponer, se busca un equivalente por nombre, sinónimo o significado.
   Los embeddings de conceptos y sinónimos se generan con NaN y se consultan con
   distancia coseno exacta de pgvector; el catálogo actual no usa índice HNSW.
2. Las propuestas conservan definición sugerida, evidencia y conceptos cercanos.
   La recurrencia marca como prioritaria una propuesta con **tres apariciones en
   dos productos**.
3. Las ediciones entran en una `VersionOntologia` candidata; no modifican
   directamente la activa. Los conceptos se **retiran, no se borran**.
4. Una versión candidata debe superar todas las preguntas de competencia. Los
   cambios rutinarios requieren un revisor superusuario; dianas y normas exigen
   dos revisores distintos.
5. El Taller de ontología ofrece jerarquía, ficha, propuestas, contradicciones,
   diferencias entre versiones, preguntas y exploración de grafo con Cytoscape.js.
   `exportar_ontologia` publica la versión activa como OWL/SKOS en Turtle o RDF/XML.

Las reglas conceptuales y los criterios de contradicción, certeza y reevaluación
están desarrollados en [ontologia.md §§6–7](./ontologia.md#6-cómo-crece-la-ontología).

**Límite actual:** el plan prevé anclar cada informe a la versión de ontología
utilizada, pero `EjecucionAnalisis`/`RevisionInforme` aún no tienen esa relación;
el manifiesto de cribado mantiene `ontology_version_id` como `null`. Por tanto,
la existencia de versiones de ontología no debe interpretarse como trazabilidad
completa de informe a ontología.

## 6. Bucle científico

| Etapa | Módulos y salida | Compuerta principal |
| --- | --- | --- |
| Fórmula y proceso | `productos`: borrador con ingredientes, operaciones y parámetros | Solicitar análisis congela la versión de forma idempotente |
| Diagnóstico | `informes` + `investigacion`: ejecución y aseveraciones con fuentes | Filtro de salida, verificación de citas y revisión DatosCol |
| Publicación | `informes`: revisión corregida/devuelta/publicada con auditoría | El dueño consulta contenido publicado, no borradores de IA |
| Composición | `composicion` + acervo: cantidades y transformaciones con procedencia | Cantidades disponibles y revisión de la estimación |
| Mejoras | `composicion`: beneficio, riesgo, comprobación y orden explícito | Diagnóstico publicado y revisión |
| Atributos | `atributos`: candidatos, declaraciones e hipótesis | Composición publicada; requisitos de evidencia por candidato |
| Decisión | `decisiones`: `cribado`, `ensayo` o `no_invertir` y regla de rango | Existe una mejora o candidato que decidir |
| Cribado / laboratorio | `cribado`, `validacion`: paquetes, resultados, muestras e informes | Manifiesto/checksum e importación idempotente; PDF privado y resultado medido en revisión |
| Ficha de evidencia | `evidencia` + WeasyPrint: PDF con procedencia, certeza y condiciones | Aprobación para distribución; invalidación bloquea descarga |
| Versiones | `productos`, `informes`: comparación y linaje de conclusiones | Reutilizar solo dependencias vigentes; reabrir las afectadas |

La telemetría registra hitos, costos por intento, trabajo de revisión y resolución
`acervo`/`nuevo`/`mixto`/`pendiente`. Sus funciones ORM devuelven agregados
permitidos; la conexión real de Metabase y sus paneles quedan para el servidor.

## 7. Límites de la versión actual

- Wompi, correo transaccional y el servidor real Hetzner/Coolify están pendientes.
- No hay worker asíncrono, programación ni reintentos automáticos desplegados.
- Las empresas y usuarios los crea un superusuario; el registro/aprobación y el
  ciclo de cancelación de cuentas no están implementados.
- La verificación de una cita no sustituye la validación científica humana ni una
  medición de laboratorio; la firma regulatoria INVIMA queda fuera de la v1.
- Los artefactos de Compose, respaldo y seguridad existen, pero no demuestran por
  sí mismos preparación para producción. Deben ejecutarse en el entorno real las
  comprobaciones previas al lanzamiento descritas en
  [../deploy/README.md](../deploy/README.md).

## 8. Referencias

- [Plan de desarrollo](./plan-desarrollo.md): comportamiento, roles, compuertas y
  decisiones técnicas.
- [Plan de trabajo](./plan-trabajo.md): fases, unidades y criterios de aceptación.
- [Ontología dinámica](./ontologia.md): tres niveles, evidencia, procedencia,
  certeza y gobierno.
- [Telemetría](./telemetria.md): indicadores, agregación, acceso y conservación.
- [Despliegue](../deploy/README.md): Compose/Coolify, secretos, PostgreSQL,
  pgvector, medios privados y ejecución de comandos.
- [README del proyecto](../README.md): aplicaciones, flujo, comandos, instalación,
  pruebas y estado actual.
