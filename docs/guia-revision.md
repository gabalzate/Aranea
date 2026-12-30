# ARANEA · Guía de revisión de principio a fin

Usa un entorno aislado con una empresa ficticia, otra para probar el aislamiento, una cuenta de cliente y una cuenta de revisión con los permisos correspondientes. No uses datos reales ni inicies procesos con proveedores de pago sin autorización.

## 1. Acceso y roles

Prepara un producto de prueba con una versión congelada y otro en borrador. El cliente solo debe ver sus productos. El superusuario puede revisar estados de las empresas desde Administración, sin abrir fórmulas desde Seguimiento. Sustituye los identificadores de las rutas por los del entorno de prueba.

## 2. Como dueño del producto

- [ ] **Inicio** — http://127.0.0.1:8000/ · al iniciar sesión o volver al inicio, entras directamente en Productos. Comprueba el nombre de la empresa y las categorías.
- [ ] **Portafolio** — http://127.0.0.1:8000/productos/ · solo los productos de tu empresa.
- [ ] **Nuevo producto** — indica solo el nombre y la categoría. En **Editar producto** puedes añadir un objetivo comercial o dejarlo en blanco.
- [ ] **Fórmula y proceso en borrador** — abre el expediente de un producto en borrador. Añade un ingrediente y describe una acción con tus palabras. Pulsa **+ Añadir paso**, repite y comprueba el orden. Cada paso guardado muestra una idea orientativa generada por reglas locales, no una recomendación científica validada. Prueba también a reordenar los pasos y a editar su descripción.
- [ ] **Tipo de operación** — el tipo es el nombre corto de la acción. Con «Horneado» en el catálogo, escribe «Horneo el pan» y añade el paso sin rellenar el tipo. Verifica que la sugerencia no se guarde sola. Pulsa **Confirmar tipo** o **Elegir otro tipo**. Si no hay una coincidencia clara, escribe tu propio tipo o deja el paso sin clasificar.
- [ ] **Versión congelada** — http://127.0.0.1:8000/productos/<id>/ · comprueba en solo lectura los ingredientes con cantidades, pasos en orden, marcas de maquila y parámetros faltantes.
- [ ] **Solicitar análisis** — congela la versión y pone su diagnóstico en espera. Para que avance debe estar activo el [procesador de investigación](worker.md).
- [ ] **Estado del análisis** — http://127.0.0.1:8000/informes/ejecuciones/<id>/ · «Estado del análisis»; las afirmaciones aparecen solo cuando el equipo revisor publica.
- [ ] **Comparar versiones** — http://127.0.0.1:8000/productos/<id>/comparar/ · diferencias de ingredientes/pasos e historial de revisiones.

## 3. Como superusuario: revisión y publicación

En http://127.0.0.1:8000/ entra en **Administración**. No necesitas crear productos propios.

- [ ] **Motor de investigación** — si está detenido, **Iniciar motor de investigación** procesa la cola pendiente y los envíos futuros de todas las empresas. También aparece en **Revisión de informes**. Pulsa el botón solo si quieres iniciar investigaciones reales que pueden consumir créditos. [Estados y configuración](worker.md).

- [ ] **Seguimiento de productos** — http://127.0.0.1:8000/informes/productos/ · al registrarse, un producto aparece en borrador, con diagnóstico no solicitado. Comprueba la última versión y su diagnóstico. Una solicitud pendiente no es todavía un informe.

- [ ] **Cola de revisión** — http://127.0.0.1:8000/informes/revisiones/ · abre solo los informes en cola o en revisión.
- [ ] **Solicitudes en espera** — debajo de la cola, comprueba la empresa, el producto y la versión enviada (por ejemplo, **Producto de prueba · v1**). «Pendiente» significa que el diagnóstico aún no empezó; «Ejecutando», que está en curso. Espera a que el informe aparezca en la cola para abrirlo. Si el dueño crea un borrador v2, Seguimiento muestra v2 y la solicitud de v1 sigue aquí hasta que termine el diagnóstico.
- [ ] **Revisión del producto** — http://127.0.0.1:8000/informes/revisiones/<id>/ · cada afirmación con procedencia, certeza, fuente (DOI), pasaje y las tres capas (bibliográfica/estructural/mecanística).
- [ ] **Comprobar la evidencia** — que el pasaje de la fuente respalda la afirmación; la cita está verificada contra Crossref/PubMed.
- [ ] **Acciones** — marcar capa, corregir texto (con motivo, queda auditoría), devolver (con motivo) o publicar (registra revisor y fecha).
- [ ] **Aislamiento** — un usuario de otra empresa no puede abrir estas URLs (404/403).

### Modelo y consumo (solo superusuarios)

En **Administración → Modelo y consumo**, selecciona un modelo registrado o escribe un ID nuevo compatible con NaN. Guarda y comprueba el modelo actual. ARANEA valida el formato sin consultar al proveedor. El cambio afecta a todas las empresas, solo para solicitudes nuevas de diagnóstico y mejoras.

Abre el detalle de un producto para comprobar el modelo asignado a cada ejecución anterior. Los totales incluyen reintentos y todas las versiones, sin tiempo de cola ni revisión. «—» indica falta de medición; los datos parciales solo suman lo conocido. Los costes de API se separan por moneda y tipo. La estimación provisional de ARANEA (0,01 COP por token de entrada y 0,03 COP por token de salida) no es una factura.

### Revisión del piloto científico (solo superusuarios)

1. Abre la revisión desde la cola e inicia la revisión. Contrasta cada pasaje,
   su nivel de acceso, las objeciones y los límites con la propuesta exacta.
2. Confirma por separado la identidad de las citas y el respaldo científico.
   Justifica cada aprobación o exclusión. Editar deja la decisión pendiente:
   restaura el texto auditado y vuelve a decidir, o excluye la afirmación.
   Un texto diferente requiere otra auditoría fuera de esta pantalla.
3. Publica solo cuando ya no queden pendientes y haya alguna aprobación.
   Si la página quedó desactualizada, recárgala antes de volver a decidir.
4. Conserva el enlace de la revisión publicada. Desde allí puedes iniciar una
   corrección: vuelve a decidir todas las afirmaciones en la nueva revisión.
   La empresa sigue viendo la copia anterior en el diagnóstico hasta la nueva
   publicación y puede desplegar versiones anteriores después.

## 4. El ciclo científico

- [ ] Revisar la composición, la procedencia y las estimaciones de cada compuesto.
- [ ] Verificar las mejoras y los atributos con sus respectivas vías de evidencia.
- [ ] Comprobar que la decisión tiene una regla registrada y que la ficha PDF conserva certeza, condiciones, leyendas y versión.

## 5. Ontología (admin)

- [ ] **Taller** — http://127.0.0.1:8000/ontologia/ · jerarquía, fichas de concepto, propuestas, contradicciones, versiones, preguntas de competencia.
- [ ] **Grafo** — http://127.0.0.1:8000/ontologia/grafo/ · explorador Cytoscape de conceptos y relaciones, con filtros y lista accesible de respaldo.
- [ ] **Versiones** — http://127.0.0.1:8000/ontologia/versiones/ · certificar (doble revisor para dianas/normas), retirar-no-borrar.
- [ ] **Exportación** — http://127.0.0.1:8000/ontologia/exportar/turtle/ (o `/xml/`) · SKOS/OWL de la ontología activa.

## 6. Comandos de operación (terminal)

```sh
# Desde la raíz del proyecto
DJANGO_DEBUG=true uv run python manage.py diagnosticar <producto> --empresa <empresa>   # investigación real
DJANGO_DEBUG=true uv run python manage.py componer <producto> --empresa <empresa>       # composición
DJANGO_DEBUG=true uv run python manage.py mejorar <producto> --empresa <empresa>        # mejoras
DJANGO_DEBUG=true uv run python manage.py atributos <producto> --empresa <empresa>      # atributos
DJANGO_DEBUG=true uv run python manage.py decidir <producto> --empresa <empresa> --tipo <cribado|ensayo|no_invertir> --regla "..."
DJANGO_DEBUG=true uv run python manage.py enriquecer_ontologia                      # compuestos/transformaciones del caso de ejemplo
DJANGO_DEBUG=true uv run python manage.py regenerar_embeddings                      # vectores de la ontología
DJANGO_DEBUG=true uv run python manage.py exportar_ontologia --format turtle --out ontologia.ttl
DJANGO_DEBUG=true uv run python manage.py aceptacion                                # aceptación 7/7 (revierte sus datos)
```

## 7. Checklist de aceptación (lo que debe sostenerse)

- [ ] Una empresa no ve ni altera datos de otra (productos, ejecuciones, afirmaciones, fichas).
- [ ] Nada se publica sin revisión humana; la publicación registra quién y cuándo.
- [ ] Cada afirmación tiene procedencia y certeza; una cita no verificada no se acepta.
- [ ] Una investigación fallida se reanuda desde el último paso válido.
- [ ] Una invalidación posterior bloquea la descarga de la ficha.
- [ ] Nada privado (nombres, proporciones completas, secuencia completa) sale hacia la IA.
- [ ] La ficha une procedencia + certeza + condiciones y no puede ocultar las leyendas.
- [ ] La ontología crece por versiones; retirar no borra; dianas/normas exigen doble revisor.

## 8. Pruebas automatizadas

```sh
uv run python manage.py test --noinput
uv run python -m unittest discover -s investigacion -t .   # paquete de investigación
```

## 9. Antes de producción

Revisar permisos, configuración de servicios y privacidad. Para el [piloto científico](motor-piloto.md) aplicar primero el [plan de validación](plan-rigor-cientifico.md). Una prueba en sombra no autoriza publicar.
