# ARANEA · Guía de revisión de principio a fin

**Para la verificación manual del responsable · 28 de diciembre de 2026**

Esta guía recorre la plataforma completa con los dos roles y los dos casos ya
cargados. Sirve para revisar a mano, antes de producción, que el flujo se
sostiene y que el criterio de evidencia se cumple.

## 1. Acceso y roles

Servidor de desarrollo: **http://127.0.0.1:8000**

| Rol | Usuario | Empresa | Para qué |
| --- | --- | --- | --- |
| Dueño del producto | `User1Test1` | Test1 | Cargar fórmula/proceso, solicitar análisis, ver el diagnóstico publicado y la ficha |
| DatosCol (revisor) | `admin` | DatosCol | Revisar y publicar informes, gestionar la ontología, ver la cola y el grafo |

> Por aislamiento, `admin` (DatosCol) **no ve** los productos de Test1. Para ver
> el kéfir o el maní como dueño, entra con `User1Test1`. Las contraseñas son las
> que definiste; si no las recuerdas, `DJANGO_DEBUG=true uv run python manage.py changepassword <usuario>`.

Casos cargados: **Kafir** (kéfir, producto 1) y **Maní de limón** (producto 10),
ambos de Test1. El maní ya tiene el flujo completo y una ficha aprobada.

## 2. Como dueño del producto (User1Test1)

- [ ] **Inicio** — http://127.0.0.1:8000/ · saludo con el nombre de la empresa, estética oscura con menta y titular en serif.
- [ ] **Portafolio** — http://127.0.0.1:8000/productos/ · solo los productos de Test1 (Kafir y Maní de limón).
- [ ] **Fórmula y proceso** — http://127.0.0.1:8000/productos/10/ · ingredientes con cantidades, pasos en orden, marcas de maquila y parámetros faltantes. La versión congelada se ve en solo lectura.
- [ ] **Solicitar análisis** — botón en la página del borrador (crea la ejecución; la investigación se corre con el comando `diagnosticar`).
- [ ] **Estado del análisis** — http://127.0.0.1:8000/informes/ejecuciones/26/ · «Estado del análisis»; las afirmaciones aparecen solo cuando DatosCol publica.
- [ ] **Comparar versiones** — http://127.0.0.1:8000/productos/10/comparar/ · diferencias de ingredientes/pasos e historial de revisiones.

## 3. Como DatosCol (admin): revisión y publicación

- [ ] **Cola de revisión** — http://127.0.0.1:8000/informes/revisiones/ · revisiones en cola/en revisión.
- [ ] **Revisión del maní** — http://127.0.0.1:8000/informes/revisiones/24/ · cada afirmación con procedencia, certeza, fuente (DOI), pasaje y las tres capas (bibliográfica/estructural/mecanística).
- [ ] **Comprobar la evidencia** — que el pasaje de la fuente respalda la afirmación; la cita está verificada contra Crossref/PubMed.
- [ ] **Acciones** — marcar capa, corregir texto (con motivo, queda auditoría), devolver (con motivo) o publicar (registra revisor y fecha).
- [ ] **Aislamiento** — un usuario de otra empresa no puede abrir estas URLs (404/403).

## 4. El ciclo científico (maní de limón)

Ya corrido; revisa los resultados:

- [ ] **Composición** — revisión 26 (publicada). A nivel de compuestos: limoneno 0.270 g, citral 0.036 g (calculada/probable, con la cadena de estimaciones visible).
- [ ] **Mejoras** — revisión 27 (publicada), 6 opciones ordenadas por pertinencia.
- [ ] **Atributos** — revisión 28 (publicada), 3 candidatos con su vía de evidencia.
- [ ] **Decisión** — registrada con la regla de rango.
- [ ] **Ficha de evidencia** — PDF aprobado: http://127.0.0.1:8000/evidencia/fichas/5/descargar/ · cada bloque con procedencia + certeza + condiciones, leyendas fijas y sello de versión/revisión/fecha. (Copia local: `/tmp/mani-ficha.pdf`.)

## 5. Ontología (admin)

- [ ] **Taller** — http://127.0.0.1:8000/ontologia/ · jerarquía, fichas de concepto, propuestas, contradicciones, versiones, preguntas de competencia.
- [ ] **Grafo** — http://127.0.0.1:8000/ontologia/grafo/ · explorador Cytoscape de conceptos y relaciones, con filtros y lista accesible de respaldo.
- [ ] **Versiones** — http://127.0.0.1:8000/ontologia/versiones/ · certificar (doble revisor para dianas/normas), retirar-no-borrar.
- [ ] **Exportación** — http://127.0.0.1:8000/ontologia/exportar/turtle/ (o `/xml/`) · SKOS/OWL de la ontología activa.

## 6. Comandos de operación (terminal)

```sh
cd /home/jitter/Documents/ARANEA
DJANGO_DEBUG=true uv run python manage.py diagnosticar <producto> --empresa Test1   # investigación real
DJANGO_DEBUG=true uv run python manage.py componer <producto> --empresa Test1       # composición
DJANGO_DEBUG=true uv run python manage.py mejorar <producto> --empresa Test1        # mejoras
DJANGO_DEBUG=true uv run python manage.py atributos <producto> --empresa Test1      # atributos
DJANGO_DEBUG=true uv run python manage.py decidir <producto> --empresa Test1 --tipo <cribado|ensayo|no_invertir> --regla "..."
DJANGO_DEBUG=true uv run python manage.py enriquecer_ontologia                      # compuestos/transformaciones del maní
DJANGO_DEBUG=true uv run python manage.py regenerar_embeddings                      # vectores de la ontología
DJANGO_DEBUG=true uv run python manage.py exportar_ontologia --format turtle --out ontologia.ttl
DJANGO_DEBUG=true uv run python manage.py aceptacion                                # aceptación 7/7 (revierte sus datos)
```

## 7. Checklist de aceptación (lo que debe sostenerse)

- [ ] Una empresa no ve ni altera datos de otra (productos, ejecuciones, afirmaciones, fichas).
- [ ] Nada se publica sin revisión de DatosCol; la publicación registra quién y cuándo.
- [ ] Cada afirmación tiene procedencia y certeza; una cita no verificada no se acepta.
- [ ] Una investigación fallida se reanuda desde el último paso válido.
- [ ] Una invalidación posterior bloquea la descarga de la ficha.
- [ ] Nada privado (nombres, proporciones completas, secuencia completa) sale hacia la IA.
- [ ] La ficha une procedencia + certeza + condiciones y no puede ocultar las leyendas.
- [ ] La ontología crece por versiones; retirar no borra; dianas/normas exigen doble revisor.

## 8. Pruebas automatizadas

```sh
uv run python manage.py test --noinput        # 445 pruebas
uv run python -m unittest discover -s investigacion -t .   # paquete de investigación
```

## 9. Pendiente antes de producción

Wompi (cobro), correo transaccional, servidor Hetzner, worker asíncrono
(Procrastinate), conexión de Metabase, y la revisión nativa de código por corte.
