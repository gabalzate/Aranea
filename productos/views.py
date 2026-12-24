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
from django.db.models import Max
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from productos.forms import (
    IngredienteForm,
    OperacionForm,
    ParametroForm,
    ProductoForm,
)
from productos.models import Ingrediente, Operacion, Parametro, Producto, Version


#: Shown as an error message when a form is rejected (spec S7): the data
#: was not saved, and the per-field errors explain why.
_NOT_SAVED = "Los datos no se guardaron: revisa los errores del formulario."

#: Shown in place of an empty step type in confirmation messages (spec
#: S10): the owner may leave the type empty and ARANEA proposes it later.
_SIN_CLASIFICAR = "Sin clasificar"

#: Shown when a formula/process mutation targets a non-draft version.
_FROZEN_VERSION = "Una versión congelada no se puede editar."


def _paso_nombre(operacion):
    """The step's type, or the unclassified mark when it is empty."""
    return operacion.tipo or _SIN_CLASIFICAR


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
):
    """Render the draft page, with any invalid form bound to its errors.

    HTMX requests (the draft page's mutation forms) receive the #draft
    fragment only; plain requests receive the full page.
    """
    version = _current_version(producto)
    pasos = []
    for operacion in version.operaciones.order_by("orden", "pk"):
        form = (parametro_forms or {}).get(operacion.pk) or ParametroForm()
        pendiente = operacion.ejecutada_por_tercero and (
            operacion.parametros.filter(faltante=True).exists()
        )
        pasos.append((operacion, form, pendiente))
    is_fragment = request.headers.get("HX-Request") == "true"
    context = {
        "producto": producto,
        "version": version,
        "editable": version.estado == Version.Estado.BORRADOR,
        "ingredientes": version.ingredientes.order_by("pk"),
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
    """The company's products only, each linking to its draft page."""
    productos = Producto.objects.for_user(request.user).order_by("nombre")
    return render(request, "productos/producto_list.html", {"productos": productos})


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
        {"form": form, "heading": "Editar paso", "producto": producto},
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
