"""Views for the product, formula and process screens (spec S3).

Every view requires a logged-in company user and resolves its records
through objects.for_user(request.user), so a URL of one company returns
404 for a user of another (spec S5). Mutations are POST-only and redirect
back to the draft page after a successful post; an invalid form re-renders
the page with errors and saves nothing. The draft page's mutation forms
post through HTMX and replace the #draft element; HTMX requests receive
the draft fragment only, while plain requests receive the full page.

Every successful mutation shows a Spanish confirmation message through
the Django messages framework, and a rejected form shows a short "not
saved" line (spec S7). The fragment response carries the message inside
#draft so the user sees it after the HTMX swap.
"""

from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Max, Prefetch
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.crypto import constant_time_compare
from django.views.decorators.http import require_GET, require_POST

from atributos.models import AtributoCandidato
from composicion.models import OpcionMejora
from decisiones.models import Decision
from evidencia.models import FichaEvidencia
from informes.models import EjecucionAnalisis, RevisionInforme
from productos.forms import (
    IngredienteForm,
    OperacionForm,
    ParametroForm,
    ProductoForm,
)
from productos.models import Ingrediente, Operacion, Parametro, Producto, Version
from productos.orientacion import idea_para_paso
from productos.tipos import catalogo, sugerencia
from productos.versiones import crear_borrador


#: Shown as an error message when a form is rejected (spec S7): the data
#: was not saved, and the per-field errors explain why.
_NOT_SAVED = "Los datos no se guardaron: revisa los errores del formulario."

#: Shown in place of an empty step type in confirmation messages (spec
#: S10): the owner may leave the type empty without accepting a suggestion.
_SIN_CLASIFICAR = "Sin clasificar"

#: Shown when a formula/process mutation targets a non-draft version.
_FROZEN_VERSION = "Una versión congelada no se puede editar."


def _paso_nombre(operacion):
    """The step's type, or the unclassified mark when it is empty."""
    return operacion.tipo or _SIN_CLASIFICAR


def _approved_fichas(user, producto=None):
    """Return approved sheets for published revisions in the user's company."""
    fichas = (
        FichaEvidencia.objects.for_user(user)
        .filter(
            estado=FichaEvidencia.Estado.APROBADA_VIGENTE,
            revision__estado=RevisionInforme.Estado.PUBLICADA,
        )
        .select_related("revision__ejecucion__version__producto")
        .order_by("revision__ejecucion__version__producto__nombre", "pk")
    )
    if producto is not None:
        fichas = fichas.filter(revision__ejecucion__version__producto=producto)
    return fichas


def _current_version(producto):
    """The product's latest version; 404 when the product has none."""
    version = producto.versiones.order_by("-numero").first()
    if version is None:
        raise Http404("The product has no version.")
    return version


def _reject_frozen_version(request, version):
    """Redirect a non-draft mutation to its read-only version page."""
    if version.estado == Version.Estado.BORRADOR:
        return None
    messages.error(request, _FROZEN_VERSION)
    return redirect("version_detail", pk=version.producto_id)


def _render_draft(
    request,
    producto,
    ingrediente_form=None,
    operacion_form=None,
    parametro_forms=None,
    *,
    historica=None,
):
    """Render the draft page, with any invalid form bound to its errors.

    HTMX requests (the draft page's mutation forms) receive the #draft
    fragment only; plain requests receive the full page.
    """
    version = historica or _current_version(producto)
    ingredientes = Ingrediente.objects.for_user(request.user).filter(version=version).order_by("pk")
    editable = historica is None and version.estado == Version.Estado.BORRADOR
    versiones = Version.objects.for_user(request.user).filter(producto=producto).order_by("-numero")
    tipos = catalogo() if editable else []
    pasos = []
    operaciones = (
        Operacion.objects.for_user(request.user)
        .filter(version=version)
        .order_by("orden", "pk")
        .prefetch_related(Prefetch("parametros", Parametro.objects.for_user(request.user).order_by("pk")))
    )
    for operacion in operaciones:
        form = (parametro_forms or {}).get(operacion.pk) or ParametroForm()
        form.auto_id = f"parametro_{operacion.pk}_%s"
        pendiente = operacion.ejecutada_por_tercero and (
            any(p.faltante for p in operacion.parametros.all())
        )
        idea = idea_para_paso(operacion, ingredientes)
        oferta = sugerencia(operacion, tipos) if editable else None
        pasos.append((operacion, form, pendiente, idea, oferta))
    is_fragment = request.headers.get("HX-Request") == "true"
    context = {
        "producto": producto,
        "version": version,
        "fichas_aprobadas": _approved_fichas(request.user, producto).filter(
            revision__ejecucion__version=version
        ),
        "historica": historica,
        "versiones": versiones,
        "diagnostico": _latest_execution_for(
            request.user, version, EjecucionAnalisis.Tipo.DIAGNOSTICO
        ),
        "editable": editable,
        "tipos": tipos,
        "can_compare": len(versiones) >= 2,
        "ingredientes": ingredientes,
        "pasos": pasos,
        "ingrediente_form": ingrediente_form or IngredienteForm(),
        "operacion_form": operacion_form or OperacionForm(),
        # The fragment renders on its own and must show the messages
        # itself; on the full page base.html already showed them.
        "is_fragment": is_fragment,
    }
    template = (
        "productos/draft.html" if is_fragment else "productos/version_detail.html"
    )
    return render(request, template, context)


@login_required
def producto_list(request):
    """The company's products only, with links to drafts and approved sheets."""
    productos = Producto.objects.for_user(request.user).order_by("nombre")
    fichas_por_producto = {}
    for ficha in _approved_fichas(request.user):
        producto_pk = ficha.revision.ejecucion.version.producto_id
        fichas_por_producto.setdefault(producto_pk, []).append(ficha)
    # Preserve first-seen category order without reordering the alphabetical list.
    categorias_productos = list(
        dict.fromkeys(
            producto.categoria
            for producto in sorted(productos, key=lambda p: p.pk)
            if producto.categoria
        )
    )
    productos_con_fichas = [
        (producto, fichas_por_producto.get(producto.pk, []))
        for producto in productos
    ]
    return render(
        request,
        "productos/producto_list.html",
        {
            "productos": productos,
            "productos_con_fichas": productos_con_fichas,
            "categorias_productos": categorias_productos,
        },
    )


@login_required
def producto_create(request):
    """Create a product and its first draft version in one transaction."""
    if request.method == "POST":
        form = ProductoForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                producto = form.save(commit=False)
                producto.empresa = request.user.empresa
                producto.save()
                Version.objects.create(
                    numero=1,
                    estado=Version.Estado.BORRADOR,
                    fecha=date.today(),
                    producto=producto,
                    empresa=producto.empresa,
                )
            messages.success(request, f"Producto creado: {producto.nombre}")
            return redirect("version_detail", pk=producto.pk)
        messages.error(request, _NOT_SAVED)
    else:
        form = ProductoForm()
    return render(
        request,
        "productos/form.html",
        {"form": form, "heading": "Nuevo producto", "producto": None},
    )


@login_required
def producto_edit(request, pk):
    """Edit a product of the user's company."""
    producto = get_object_or_404(Producto.objects.for_user(request.user), pk=pk)
    if request.method == "POST":
        form = ProductoForm(request.POST, instance=producto)
        if form.is_valid():
            form.save()
            messages.success(request, f"Producto editado: {producto.nombre}")
            return redirect("version_detail", pk=producto.pk)
        messages.error(request, _NOT_SAVED)
    else:
        form = ProductoForm(instance=producto)
    return render(
        request,
        "productos/form.html",
        {"form": form, "heading": "Editar producto", "producto": producto},
    )


@login_required
def version_detail(request, pk):
    """The draft version page of a product: formula and process."""
    producto = get_object_or_404(Producto.objects.for_user(request.user), pk=pk)
    return _render_draft(request, producto)


@login_required
@require_POST
def version_modificar(request, pk, version_pk):
    with transaction.atomic():
        # Serialize even when a second submission arrives after a new freeze.
        producto = get_object_or_404(
            Producto.objects.for_user(request.user).select_for_update(), pk=pk
        )
        origen = get_object_or_404(
            Version.objects.for_user(request.user), producto=producto, pk=version_pk
        )
        if origen == _current_version(producto) and origen.estado == Version.Estado.CONGELADA:
            nueva = crear_borrador(origen)
            messages.success(request, f"Borrador v{nueva.numero} creado a partir de v{origen.numero}.")
        else:
            messages.info(request, "No se creó otro borrador. Estás viendo la versión actual.")
    return redirect("version_detail", pk=pk)


@login_required
@require_GET
def version_historial(request, pk, version_pk):
    producto = get_object_or_404(Producto.objects.for_user(request.user), pk=pk)
    version = get_object_or_404(
        Version.objects.for_user(request.user), producto=producto, pk=version_pk
    )
    return _render_draft(request, producto, historica=version)


def _published_revision_for(user, version, tipo):
    """Latest published revision of one analysis type for the version."""
    return (
        RevisionInforme.objects.for_user(user)
        .filter(
            ejecucion__version=version,
            ejecucion__tipo=tipo,
            estado=RevisionInforme.Estado.PUBLICADA,
        )
        .select_related("ejecucion")
        .order_by("-fecha_decision", "-pk")
        .first()
    )


def _latest_execution_for(user, version, tipo):
    """Latest execution of one analysis type for the version."""
    return (
        EjecucionAnalisis.objects.for_user(user)
        .filter(version=version, tipo=tipo)
        .order_by("-fecha", "-pk")
        .first()
    )


@login_required
def producto_expediente(request, pk):
    """Owner product hub with each section's unlock state (spec 3.1)."""
    producto = get_object_or_404(Producto.objects.for_user(request.user), pk=pk)
    version = _current_version(producto)
    has_ingredients = version.ingredientes.exists()
    has_steps = version.operaciones.exists()
    has_quantities = version.ingredientes.filter(cantidad__isnull=False).exists()

    diagnostico_revision = _published_revision_for(
        request.user, version, EjecucionAnalisis.Tipo.DIAGNOSTICO
    )
    composicion_revision = _published_revision_for(
        request.user, version, EjecucionAnalisis.Tipo.COMPOSICION
    )
    diagnostico_ejecucion = _latest_execution_for(
        request.user, version, EjecucionAnalisis.Tipo.DIAGNOSTICO
    )
    composicion_ejecucion = _latest_execution_for(
        request.user, version, EjecucionAnalisis.Tipo.COMPOSICION
    )
    mejoras_ejecucion = _latest_execution_for(
        request.user, version, EjecucionAnalisis.Tipo.MEJORAS
    )
    aprobada = _approved_fichas(request.user, producto).filter(
        revision__ejecucion__version=version
    ).first()
    puede_comparar = (
        Version.objects.for_user(request.user).filter(producto=producto).count()
        >= 2
    )
    has_options = (
        OpcionMejora.objects.for_user(request.user)
        .filter(version=version)
        .exists()
        or AtributoCandidato.objects.for_user(request.user)
        .filter(version=version)
        .exists()
    )
    has_assay = (
        Decision.objects.for_user(request.user)
        .filter(version=version, tipo=Decision.Tipo.ENSAYO)
        .exists()
    )
    has_attribute_decision = (
        Decision.objects.for_user(request.user)
        .filter(version=version, atributo_candidato__isnull=False)
        .exists()
    )

    def seccion(clave, nombre, descripcion, **extra):
        values = {
            "clave": clave,
            "nombre": nombre,
            "descripcion": descripcion,
            "bloqueada": False,
            "mensaje": "",
            "nota": "",
            "url": None,
            "accion": "",
            "estado_label": "Disponible",
            "ejecucion": None,
        }
        values.update(extra)
        return values

    # Diagnóstico: requestable with ingredients and steps, readable when published.
    if diagnostico_revision is not None:
        diagnostico = seccion(
            "diagnostico",
            "Diagnóstico",
            "Mapa de producción y comparación internacional por operación.",
            url=reverse(
                "ejecucion_detail", args=[diagnostico_revision.ejecucion_id]
            ),
            accion="Ver diagnóstico",
            estado_label="Publicado",
            ejecucion=diagnostico_revision.ejecucion,
        )
    elif not (has_ingredients and has_steps):
        diagnostico = seccion(
            "diagnostico",
            "Diagnóstico",
            "Mapa de producción y comparación internacional por operación.",
            bloqueada=True,
            mensaje="Completa tus ingredientes y tu proceso",
            estado_label="Bloqueada",
        )
    else:
        diagnostico = seccion(
            "diagnostico",
            "Diagnóstico",
            "Mapa de producción y comparación internacional por operación.",
            url=(
                reverse("ejecucion_detail", args=[diagnostico_ejecucion.pk])
                if diagnostico_ejecucion is not None
                else reverse("version_detail", args=[producto.pk])
            ),
            accion=(
                "Ver estado del análisis"
                if diagnostico_ejecucion is not None
                else "Solicitar análisis"
            ),
            estado_label=(
                "Solicitado" if diagnostico_ejecucion is not None else "Disponible"
            ),
            ejecucion=diagnostico_ejecucion,
        )

    # Composición: requestable with ingredient quantities, readable when published.
    if composicion_revision is not None:
        composicion = seccion(
            "composicion",
            "Composición",
            "Inventario estimado del producto terminado, cada cifra con su procedencia.",
            url=reverse("composicion_producto", args=[producto.pk]),
            accion="Ver composición",
            estado_label="Publicado",
            ejecucion=composicion_ejecucion,
        )
    elif not has_quantities:
        composicion = seccion(
            "composicion",
            "Composición",
            "Inventario estimado del producto terminado, cada cifra con su procedencia.",
            bloqueada=True,
            mensaje="Añade las cantidades de los ingredientes",
            estado_label="Bloqueada",
            ejecucion=composicion_ejecucion,
        )
    else:
        composicion = seccion(
            "composicion",
            "Composición",
            "Inventario estimado del producto terminado, cada cifra con su procedencia.",
            url=reverse("composicion_producto", args=[producto.pk]),
            accion="Ver composición",
            estado_label=(
                "Solicitado" if composicion_ejecucion is not None else "Disponible"
            ),
            ejecucion=composicion_ejecucion,
        )

    # Mejoras: unlocked when the diagnosis is published.
    if diagnostico_revision is not None:
        mejoras = seccion(
            "mejoras",
            "Mejoras",
            "Opciones de proceso y formulación ordenadas por pertinencia.",
            url=reverse("mejoras_producto", args=[producto.pk]),
            accion="Ver mejoras",
            estado_label=(
                "Solicitado" if mejoras_ejecucion is not None else "Disponible"
            ),
            ejecucion=mejoras_ejecucion,
        )
    else:
        mejoras = seccion(
            "mejoras",
            "Mejoras",
            "Opciones de proceso y formulación ordenadas por pertinencia.",
            bloqueada=True,
            mensaje="Esperando el diagnóstico",
            estado_label="Bloqueada",
        )

    # Atributos: unlocked when composition is published.
    if composicion_revision is not None:
        atributos = seccion(
            "atributos",
            "Atributos",
            "Candidatos, su evidencia directa y los estudios que aún requiere cada uno.",
            url=reverse("atributos_producto", args=[producto.pk]),
            accion="Ver atributos",
        )
    else:
        atributos = seccion(
            "atributos",
            "Atributos",
            "Candidatos, su evidencia directa y los estudios que aún requiere cada uno.",
            bloqueada=True,
            mensaje="Esperando la estimación de composición",
            estado_label="Bloqueada",
        )

    # Decisiones: unlocked with at least one improvement or candidate attribute.
    if has_options:
        decisiones = seccion(
            "decisiones",
            "Decisiones",
            "Decisión de inversión por hipótesis, con la regla de rango.",
            url=reverse("decisiones_producto", args=[producto.pk]),
            accion="Ver decisiones",
        )
    else:
        decisiones = seccion(
            "decisiones",
            "Decisiones",
            "Decisión de inversión por hipótesis, con la regla de rango.",
            bloqueada=True,
            mensaje="Todavía no hay opciones que decidir",
            estado_label="Bloqueada",
        )

    # Validación: unlocked when a decision requests a laboratory assay.
    if has_assay:
        validacion = seccion(
            "validacion",
            "Validación",
            "Laboratorio elegido, muestras, lotes e informe recibido.",
            url=reverse("validacion_muestras"),
            accion="Ver validación",
        )
    else:
        validacion = seccion(
            "validacion",
            "Validación",
            "Laboratorio elegido, muestras, lotes e informe recibido.",
            bloqueada=True,
            mensaje="No se ha decidido ningún ensayo",
            estado_label="Bloqueada",
        )

    # Ficha: unlocked with an attribute decision and an approved sheet.
    if not has_attribute_decision:
        ficha = seccion(
            "ficha",
            "Ficha de evidencia",
            "PDF con tu marca para conversar con el distribuidor.",
            bloqueada=True,
            mensaje="Falta decidir sobre un atributo",
            estado_label="Bloqueada",
        )
    elif aprobada is None:
        ficha = seccion(
            "ficha",
            "Ficha de evidencia",
            "PDF con tu marca para conversar con el distribuidor.",
            bloqueada=True,
            mensaje="Ficha en revisión",
            estado_label="Bloqueada",
        )
    else:
        ficha = seccion(
            "ficha",
            "Ficha de evidencia",
            "PDF con tu marca para conversar con el distribuidor.",
            url=reverse("ficha_evidencia_download", args=[aprobada.pk]),
            accion="Ver ficha de evidencia",
            estado_label="Aprobada",
        )

    # Asesor INVIMA: always available while the product exists; orientation only.
    asesor_invima = seccion(
        "asesor_invima",
        "Asesor INVIMA",
        "Ruta del trámite, requisitos con fuente y pendientes por candidato. "
        "Orientación, no asesoría legal.",
        url=reverse("asesor_invima", args=[producto.pk]),
        accion="Abrir asesor INVIMA",
        estado_label="Orientación",
    )

    # Versiones: always available; comparison needs two versions.
    versiones = seccion(
        "versiones",
        "Versiones",
        "Registra un cambio de receta o proceso y compara versiones.",
        url=reverse("version_compare", args=[producto.pk]),
        accion="Comparar versiones",
        nota=(
            "" if puede_comparar else "Registra un cambio para poder comparar"
        ),
    )

    return render(
        request,
        "productos/expediente.html",
        {
            "producto": producto,
            "version": version,
            "editable": version.estado == Version.Estado.BORRADOR,
            "ingredientes": version.ingredientes.order_by("pk"),
            "pasos": version.operaciones.order_by("orden", "pk"),
            "secciones": [
                diagnostico,
                composicion,
                mejoras,
                atributos,
                decisiones,
                validacion,
                ficha,
                asesor_invima,
                versiones,
            ],
        },
    )


def _compare_ingredients(version_a, version_b):
    """Compare ingredients by name, with fields in a stable display order."""
    ingredients_a = {
        ingredient.nombre: ingredient
        for ingredient in version_a.ingredientes.order_by("nombre", "pk")
    }
    ingredients_b = {
        ingredient.nombre: ingredient
        for ingredient in version_b.ingredientes.order_by("nombre", "pk")
    }
    fields = (
        ("cantidad", "Cantidad"),
        ("unidad", "Unidad"),
        ("proveedor", "Proveedor"),
    )
    modified = []
    for name in sorted(ingredients_a.keys() & ingredients_b.keys()):
        before = ingredients_a[name]
        after = ingredients_b[name]
        changes = [
            {
                "etiqueta": label,
                "antes": getattr(before, field),
                "despues": getattr(after, field),
            }
            for field, label in fields
            if getattr(before, field) != getattr(after, field)
        ]
        if changes:
            modified.append(
                {"antes": before, "despues": after, "cambios": changes}
            )
    return {
        "agregados": [
            ingredients_b[name]
            for name in sorted(ingredients_b.keys() - ingredients_a.keys())
        ],
        "eliminados": [
            ingredients_a[name]
            for name in sorted(ingredients_a.keys() - ingredients_b.keys())
        ],
        "modificados": modified,
    }


def _step_content(step):
    """The fields that identify a step independently of its position."""
    return (step.tipo, step.descripcion, step.ejecutada_por_tercero)


def _compare_steps(version_a, version_b):
    """Match unchanged content first, then modifications at one position."""
    steps_a = list(version_a.operaciones.order_by("orden", "pk"))
    unmatched_b = list(version_b.operaciones.order_by("orden", "pk"))
    unmatched_a = []
    moved = []

    for before in steps_a:
        after = next(
            (
                step
                for step in unmatched_b
                if _step_content(step) == _step_content(before)
            ),
            None,
        )
        if after is None:
            unmatched_a.append(before)
            continue
        unmatched_b.remove(after)
        if before.orden != after.orden:
            moved.append({"antes": before, "despues": after})

    fields = (
        ("tipo", "Tipo"),
        ("descripcion", "Descripción"),
        ("ejecutada_por_tercero", "Maquila"),
    )
    modified = []
    removed = []
    for before in unmatched_a:
        after = next(
            (step for step in unmatched_b if step.orden == before.orden),
            None,
        )
        if after is None:
            removed.append(before)
            continue
        unmatched_b.remove(after)
        changes = [
            {
                "etiqueta": label,
                "antes": getattr(before, field),
                "despues": getattr(after, field),
            }
            for field, label in fields
            if getattr(before, field) != getattr(after, field)
        ]
        modified.append(
            {"antes": before, "despues": after, "cambios": changes}
        )

    return {
        "agregados": unmatched_b,
        "eliminados": removed,
        "modificados": modified,
        "movidos": moved,
    }


def _published_history(user, versions):
    """Group each version's published reviews and their assertion counts."""
    revisions = (
        RevisionInforme.objects.for_user(user)
        .filter(
            ejecucion__version__in=versions,
            ejecucion__piloto__isnull=True,
            estado=RevisionInforme.Estado.PUBLICADA,
        )
        .select_related("revisor", "ejecucion__version")
        .annotate(total_aseveraciones=Count("ejecucion__aseveraciones"))
        .order_by("ejecucion__version__numero", "-fecha_decision", "-pk")
    )
    grouped = {version.pk: [] for version in versions}
    for revision in revisions:
        grouped[revision.ejecucion.version_id].append(revision)
    return [(version, grouped[version.pk]) for version in versions]


@login_required
def version_compare(request, pk):
    """Compare two versions of one product owned by the user's company."""
    producto = get_object_or_404(Producto.objects.for_user(request.user), pk=pk)
    versions_queryset = (
        Version.objects.for_user(request.user)
        .filter(producto=producto)
        .order_by("numero", "pk")
    )
    versions = list(versions_queryset)
    context = {
        "producto": producto,
        "versiones": versions,
        "version_a": None,
        "version_b": None,
        "seleccion_error": None,
    }
    if len(versions) < 2:
        return render(request, "productos/compare.html", context)

    first_id = request.GET.get("a")
    second_id = request.GET.get("b")
    if first_id and second_id:
        try:
            first_pk = int(first_id)
            second_pk = int(second_id)
        except ValueError as exc:
            raise Http404("Version identifiers must be integers.") from exc
        version_a = get_object_or_404(versions_queryset, pk=first_pk)
        version_b = get_object_or_404(versions_queryset, pk=second_pk)
        if version_a == version_b:
            context["seleccion_error"] = "Selecciona dos versiones distintas."
        else:
            context.update(
                {
                    "version_a": version_a,
                    "version_b": version_b,
                    "diff_ingredientes": _compare_ingredients(
                        version_a, version_b
                    ),
                    "diff_pasos": _compare_steps(version_a, version_b),
                    "historial_por_version": _published_history(
                        request.user, [version_a, version_b]
                    ),
                }
            )
    elif first_id or second_id:
        context["seleccion_error"] = "Selecciona las dos versiones."
    return render(request, "productos/compare.html", context)


@login_required
def ingrediente_create(request, pk):
    """Add an ingredient to the product's current draft version."""
    producto = get_object_or_404(Producto.objects.for_user(request.user), pk=pk)
    version = _current_version(producto)
    response = _reject_frozen_version(request, version)
    if response is not None:
        return response
    if request.method == "POST":
        form = IngredienteForm(request.POST)
        if form.is_valid():
            ingrediente = form.save(commit=False)
            ingrediente.version = version
            ingrediente.empresa = producto.empresa
            ingrediente.save()
            messages.success(
                request, f"Ingrediente añadido: {ingrediente.nombre}"
            )
            return redirect("version_detail", pk=pk)
        messages.error(request, _NOT_SAVED)
        return _render_draft(request, producto, ingrediente_form=form)
    return redirect("version_detail", pk=pk)


@login_required
def ingrediente_edit(request, pk):
    """Edit an ingredient of the user's company."""
    ingrediente = get_object_or_404(
        Ingrediente.objects.for_user(request.user), pk=pk
    )
    producto = ingrediente.version.producto
    response = _reject_frozen_version(request, ingrediente.version)
    if response is not None:
        return response
    if request.method == "POST":
        form = IngredienteForm(request.POST, instance=ingrediente)
        if form.is_valid():
            form.save()
            messages.success(
                request, f"Ingrediente editado: {ingrediente.nombre}"
            )
            return redirect("version_detail", pk=producto.pk)
        messages.error(request, _NOT_SAVED)
    else:
        form = IngredienteForm(instance=ingrediente)
    return render(
        request,
        "productos/form.html",
        {"form": form, "heading": "Editar ingrediente", "producto": producto},
    )


@login_required
def ingrediente_delete(request, pk):
    """Remove an ingredient of the user's company (POST only)."""
    ingrediente = get_object_or_404(
        Ingrediente.objects.for_user(request.user), pk=pk
    )
    producto_pk = ingrediente.version.producto_id
    response = _reject_frozen_version(request, ingrediente.version)
    if response is not None:
        return response
    if request.method == "POST":
        messages.success(
            request, f"Ingrediente eliminado: {ingrediente.nombre}"
        )
        ingrediente.delete()
    return redirect("version_detail", pk=producto_pk)


@login_required
def operacion_create(request, pk):
    """Append a process step at the end of the current draft version."""
    producto = get_object_or_404(Producto.objects.for_user(request.user), pk=pk)
    version = _current_version(producto)
    response = _reject_frozen_version(request, version)
    if response is not None:
        return response
    if request.method == "POST":
        form = OperacionForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                version = Version.objects.select_for_update().get(pk=version.pk)
                operacion = form.save(commit=False)
                operacion.version = version
                operacion.empresa = producto.empresa
                last = operacion.version.operaciones.aggregate(
                    last=Max("orden")
                )["last"]
                operacion.orden = (last or 0) + 1
                operacion.save()
                operacion.version.renumber_operations()
            messages.success(
                request, f"Paso añadido: {_paso_nombre(operacion)}"
            )
            return redirect("version_detail", pk=pk)
        messages.error(request, _NOT_SAVED)
        return _render_draft(request, producto, operacion_form=form)
    return redirect("version_detail", pk=pk)


@login_required
@require_POST
def operacion_confirmar_tipo(request, pk):
    pasos = Operacion.objects.for_user(request.user)
    version_id = get_object_or_404(pasos, pk=pk).version_id
    with transaction.atomic():
        version = get_object_or_404(
            Version.objects.for_user(request.user)
            .select_for_update()
            .select_related("producto"),
            pk=version_id,
        )
        paso = get_object_or_404(pasos.select_for_update(), pk=pk, version=version)
        response = _reject_frozen_version(request, version)
        if response is not None:
            return response
        producto = version.producto
        oferta = sugerencia(paso, catalogo())
        if (
            version == _current_version(producto)
            and oferta
            and constant_time_compare(oferta["token"], request.POST.get("oferta", ""))
        ):
            paso.tipo = oferta["nombre"]
            paso.save(update_fields=["tipo"])
            messages.success(request, f"Tipo confirmado: {paso.tipo}")
        else:
            messages.error(
                request, "No se guardó el tipo. Revisa el paso e inténtalo de nuevo."
            )
    return redirect("version_detail", pk=producto.pk)


@login_required
def operacion_edit(request, pk):
    """Edit a process step of the user's company (not its position)."""
    operacion = get_object_or_404(Operacion.objects.for_user(request.user), pk=pk)
    producto = operacion.version.producto
    response = _reject_frozen_version(request, operacion.version)
    if response is not None:
        return response
    if request.method == "POST":
        form = OperacionForm(request.POST, instance=operacion)
        if form.is_valid():
            form.save()
            messages.success(
                request, f"Paso editado: {_paso_nombre(operacion)}"
            )
            return redirect("version_detail", pk=producto.pk)
        messages.error(request, _NOT_SAVED)
    else:
        form = OperacionForm(instance=operacion)
    return render(
        request,
        "productos/form.html",
        {"form": form, "heading": "Editar paso", "producto": producto, "tipos": catalogo()},
    )


@login_required
def operacion_delete(request, pk):
    """Remove a step (POST only) and renumber the remaining positions."""
    operacion = get_object_or_404(Operacion.objects.for_user(request.user), pk=pk)
    version = operacion.version
    producto_pk = version.producto_id
    response = _reject_frozen_version(request, version)
    if response is not None:
        return response
    if request.method == "POST":
        messages.success(
            request, f"Paso eliminado: {_paso_nombre(operacion)}"
        )
        operacion.delete()
        version.renumber_operations()
    return redirect("version_detail", pk=producto_pk)


@login_required
@require_POST
def operacion_move(request, pk, direction):
    """Move a step up or down one position; positions stay consecutive."""
    operacion = get_object_or_404(Operacion.objects.for_user(request.user), pk=pk)
    if direction not in ("up", "down"):
        raise Http404("Steps can only be moved up or down.")
    response = _reject_frozen_version(request, operacion.version)
    if response is not None:
        return response
    pasos = list(operacion.version.operaciones.order_by("orden", "pk"))
    index = pasos.index(operacion)
    if direction == "up" and index > 0:
        neighbor = pasos[index - 1]
    elif direction == "down" and index < len(pasos) - 1:
        neighbor = pasos[index + 1]
    else:
        neighbor = None
    if neighbor is not None:
        operacion.orden, neighbor.orden = neighbor.orden, operacion.orden
        operacion.save(update_fields=["orden"])
        neighbor.save(update_fields=["orden"])
        operacion.version.renumber_operations()
        # A move past the edge changes nothing, so nothing is confirmed.
        messages.success(
            request,
            "Paso movido arriba" if direction == "up" else "Paso movido abajo",
        )
    return redirect("version_detail", pk=operacion.version.producto_id)


@login_required
def parametro_create(request, pk):
    """Add a parameter to a step of the user's company."""
    operacion = get_object_or_404(Operacion.objects.for_user(request.user), pk=pk)
    producto = operacion.version.producto
    response = _reject_frozen_version(request, operacion.version)
    if response is not None:
        return response
    if request.method == "POST":
        form = ParametroForm(request.POST)
        if form.is_valid():
            parametro = form.save(commit=False)
            parametro.operacion = operacion
            parametro.empresa = operacion.empresa
            parametro.save()
            messages.success(request, f"Parámetro añadido: {parametro.nombre}")
            return redirect("version_detail", pk=producto.pk)
        messages.error(request, _NOT_SAVED)
        return _render_draft(
            request, producto, parametro_forms={operacion.pk: form}
        )
    return redirect("version_detail", pk=producto.pk)


@login_required
def parametro_edit(request, pk):
    """Edit a parameter of the user's company."""
    parametro = get_object_or_404(Parametro.objects.for_user(request.user), pk=pk)
    producto = parametro.operacion.version.producto
    response = _reject_frozen_version(request, parametro.operacion.version)
    if response is not None:
        return response
    if request.method == "POST":
        form = ParametroForm(request.POST, instance=parametro)
        if form.is_valid():
            form.save()
            messages.success(request, f"Parámetro editado: {parametro.nombre}")
            return redirect("version_detail", pk=producto.pk)
        messages.error(request, _NOT_SAVED)
    else:
        form = ParametroForm(instance=parametro)
    return render(
        request,
        "productos/form.html",
        {"form": form, "heading": "Editar parámetro", "producto": producto},
    )


@login_required
def parametro_delete(request, pk):
    """Remove a parameter of the user's company (POST only)."""
    parametro = get_object_or_404(Parametro.objects.for_user(request.user), pk=pk)
    producto_pk = parametro.operacion.version.producto_id
    response = _reject_frozen_version(request, parametro.operacion.version)
    if response is not None:
        return response
    if request.method == "POST":
        messages.success(request, f"Parámetro eliminado: {parametro.nombre}")
        parametro.delete()
    return redirect("version_detail", pk=producto_pk)
