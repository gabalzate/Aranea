"""Owner-facing composition and improvement screens.

Every view requires a logged-in company user and resolves the product
through Producto.objects.for_user(request.user), so a URL of another
company returns 404. Read screens show only published report revisions;
the trigger endpoints enqueue the Procrastinate task via defer and never
run the research pipeline inline.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from informes.models import EjecucionAnalisis, RevisionInforme
from informes.tasks import calcular_composicion_task, generar_mejoras_task
from telemetria.seleccion import modelo_actual
from productos.models import Producto

from .models import OpcionMejora, ResultadoComposicion

_CERTEZA_LABELS = {
    "confirmada": "Confirmada",
    "probable": "Probable",
    "plausible": "Plausible",
    "hipotesis": "Hipótesis",
    "descartada": "Descartada",
}


def _producto_y_version(user, pk):
    """Return the company's product and its current version."""
    producto = get_object_or_404(Producto.objects.for_user(user), pk=pk)
    version = producto.versiones.order_by("-numero").first()
    if version is None:
        raise Http404("The product has no version.")
    return producto, version


def _has_quantities(version):
    """Whether at least one ingredient records a quantity."""
    return version.ingredientes.filter(cantidad__isnull=False).exists()


def _published_revision(user, version, tipo):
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


def _latest_execution(user, version, tipo):
    """Latest execution of one analysis type for the version."""
    return (
        EjecucionAnalisis.objects.for_user(user)
        .filter(version=version, tipo=tipo)
        .order_by("-fecha", "-pk")
        .first()
    )


def _diagnosis_published(user, version):
    """Whether the version already has a published diagnosis."""
    return (
        RevisionInforme.objects.for_user(user)
        .filter(
            ejecucion__version=version,
            ejecucion__tipo=EjecucionAnalisis.Tipo.DIAGNOSTICO,
            estado=RevisionInforme.Estado.PUBLICADA,
        )
        .exists()
    )


@login_required
@require_GET
def composicion_producto(request, pk):
    """Show the published composition results and the request status."""
    producto, version = _producto_y_version(request.user, pk)
    revision = _published_revision(
        request.user, version, EjecucionAnalisis.Tipo.COMPOSICION
    )
    resultados = []
    if revision is not None:
        resultados = list(
            ResultadoComposicion.objects.for_user(request.user)
            .filter(ejecucion=revision.ejecucion, version=version)
            .select_related("compuesto")
            .order_by("pk")
        )
        for resultado in resultados:
            resultado.certeza_label = _CERTEZA_LABELS.get(
                resultado.certeza, resultado.certeza
            )
    ejecucion = _latest_execution(
        request.user, version, EjecucionAnalisis.Tipo.COMPOSICION
    )
    return render(
        request,
        "composicion/composicion_detail.html",
        {
            "producto": producto,
            "version": version,
            "tiene_cantidades": _has_quantities(version),
            "revision_publicada": revision,
            "resultados": resultados,
            "ejecucion": ejecucion,
        },
    )


@login_required
@require_POST
def composicion_solicitar(request, pk):
    """Enqueue the composition task when ingredient quantities exist."""
    producto, version = _producto_y_version(request.user, pk)
    if not _has_quantities(version):
        messages.error(
            request,
            "Añade las cantidades de los ingredientes para solicitar la "
            "composición.",
        )
        return redirect("composicion_producto", pk=producto.pk)
    calcular_composicion_task.defer(version_id=version.pk)
    messages.success(request, "Solicitud de composición encolada.")
    return redirect("composicion_producto", pk=producto.pk)


@login_required
@require_GET
def mejoras_producto(request, pk):
    """Show published improvement options ranked by relevance."""
    producto, version = _producto_y_version(request.user, pk)
    opciones = (
        OpcionMejora.objects.for_user(request.user)
        .filter(
            version=version,
            ejecucion__tipo=EjecucionAnalisis.Tipo.MEJORAS,
            ejecucion__revisiones__estado=RevisionInforme.Estado.PUBLICADA,
        )
        .distinct()
        .order_by("-relevancia", "pk")
    )
    ejecucion = _latest_execution(
        request.user, version, EjecucionAnalisis.Tipo.MEJORAS
    )
    return render(
        request,
        "composicion/mejoras_detail.html",
        {
            "producto": producto,
            "version": version,
            "diagnostico_publicado": _diagnosis_published(
                request.user, version
            ),
            "opciones": opciones,
            "ejecucion": ejecucion,
        },
    )


@login_required
@require_POST
def mejoras_solicitar(request, pk):
    """Enqueue the improvements task once the diagnosis is published."""
    producto, version = _producto_y_version(request.user, pk)
    if not _diagnosis_published(request.user, version):
        messages.error(
            request,
            "Las mejoras requieren un diagnóstico publicado para esta versión.",
        )
        return redirect("mejoras_producto", pk=producto.pk)
    generar_mejoras_task.defer(version_id=version.pk, modelo=modelo_actual())
    messages.success(request, "Solicitud de mejoras encolada.")
    return redirect("mejoras_producto", pk=producto.pk)
