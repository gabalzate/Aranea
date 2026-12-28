# ARANEA · Plan de mejoras (sesión ~5 h)

**28 de diciembre de 2026 · feedback del responsable + avance autónomo**

Implementa el feedback de UX recibido y avanza en lo que no depende de externos.
El asesor de procesos INVIMA se sumó al plan (§3.12 de plan-desarrollo.md).

## Fase 1 · Feedback de UX (lo que el responsable está viendo)
| # | Cambio | Aceptación |
| --- | --- | --- |
| 1 | El inicio refleja las categorías de los productos (Lacteos y Frutos), no solo la categoría de la empresa | El inicio muestra las categorías reales de los productos del dueño |
| 2 | Camino desde el estado del análisis / producto hacia la ficha de evidencia (ver/descargar/imprimir) | Desde la ejecución y el producto se llega a la ficha aprobada y se descarga |
| 3 | Revisión: las tres capas en una fila, un solo botón Guardar; guardar sin recargar ni saltar al inicio (HTMX, mantener posición) | Un guardado actualiza las tres capas en el lugar, sin perder la posición |
| 4 | Navegación del Taller en recuadros/tarjetas con la línea gráfica | Enlaces del Taller como tarjetas negro+menta, no subrayados planos |
| 5 | Ficha de concepto con el estilo del sistema (definición, tipo, estado, ids) | La ficha de concepto usa los componentes del diseño |
| 6 | Grafo dirigido (flechas/dirección en las relaciones) y mejor layout | Las relaciones muestran dirección; layout legible |

## Fase 2 · Secciones del dueño sin UI (la brecha «falta plataforma»)
Pantallas web para lo que hoy va por comandos, reutilizando los servicios existentes:
- **Composición, Mejoras, Atributos y declaraciones, Decisiones, Validación** del producto (leer resultados publicados y disparar el análisis).
- **Mesa de cribado** (DatosCol) y el disparo de cribado desde Decisiones.
- **Navegación a la ficha** desde el producto/decisiones.
Aceptación: el dueño recorre estas secciones desde la interfaz, con el aislamiento por empresa y el diseño actual; los disparos encolan al worker.

## Fase 3 · Asesor de procesos INVIMA (nuevo, §3.12)
Primera versión: para un producto, listar requisitos normativos aplicables
(NormaAplicable), la ruta del trámite por categoría (registro/notificación/permiso),
pendientes por candidato y remisión a aliados. Orientación validada por DatosCol;
la firma formal queda con los aliados. Aceptación: el dueño ve la ruta y los
requisitos de su producto con fuente; una norma no verificada no se presenta como aplicable.

## Fase 4 · Verificación
Suite completa + aceptación de cada fase; limpieza de datos de prueba; publicar.

## Fuera de esta sesión (necesitan externos/decisión)
Wompi, correo transaccional, servidor Hetzner, Metabase vivo, registro/autoservicio
y ciclo de cancelación/retención (pueden entrar si el tiempo alcanza, en ese orden).

## Cierre (28 de diciembre de 2026)
Fases 1–3 implementadas y verificadas; suite completa **554 pruebas pasando**.
- Fase 1: feedback 1–6 (categorías del inicio; navegación a la ficha; capas de revisión en fila con un botón y guardado HTMX en el lugar; Taller en tarjetas; ficha de concepto con estilo; grafo dirigido).
- Fase 2: expediente del producto con estados de desbloqueo; pantallas web de Composición, Mejoras, Atributos, Decisiones, Validación y Mesa de cribado (disparos encolan al worker).
- Fase 3: asesor INVIMA (§3.12) como orientación validada por DatosCol.
- Configuración NaN: worker y corrector pasados a deepseek-v4-flash a petición del responsable.
Pendiente: verificación manual del responsable; Wompi, correo, Hetzner, Metabase vivo, registro/cancelación; revisión nativa por corte.
