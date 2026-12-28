"""Owner-facing attributes, declarations and hypotheses screens.

Every view requires a logged-in company user and resolves the product
through Producto.objects.for_user(request.user), so a URL of another
company returns 404. The read screen shows only the latest published
attributes report revision; the trigger endpoint enqueues the
Procrastinate task via defer and never runs the pipeline inline.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from informes.models import EjecucionAnalisis, RevisionInforme
from informes.tasks import generar_atributos_task
from productos.models import Producto

from .models import AtributoCandidato, Declaracion, Hipotesis


def _producto_y_version(user, pk):
    """Return the company's product and its current version."""
    producto = get_object_or_404(Producto.objects.for_user(user), pk=pk)
    version = producto.versiones.order_by("-numero").first()
    if version is None:
        raise Http404("The product has no version.")
    return producto, version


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


@login_required
@require_GET
def atributos_producto(request, pk):
    """Show published candidate attributes, declarations and open hypotheses."""
    producto, version = _producto_y_version(request.user, pk)
    composicion_revision = _published_revision(
        request.user, version, EjecucionAnalisis.Tipo.COMPOSICION
    )
    revision = _published_revision(
        request.user, version, EjecucionAnalisis.Tipo.ATRIBUTOS
    )
    candidatos = []
    declaraciones = []
    hipotesis = []
    if revision is not None:
        candidatos = list(
            AtributoCandidato.objects.for_user(request.user)
            .filter(version=version, ejecucion=revision.ejecucion)
            .order_by("pk")
        )
        declaraciones = list(
            Declaracion.objects.for_user(request.user)
            .filter(candidato__in=candidatos)
            .select_related("candidato", "norma")
            .order_by("pk")
        )
        hipotesis = list(
            Hipotesis.objects.for_user(request.user)
            .filter(version=version, estado=Hipotesis.Estado.ABIERTA)
            .order_by("pk")
        )
    ejecucion = _latest_execution(
        request.user, version, EjecucionAnalisis.Tipo.ATRIBUTOS
    )
    return render(
        request,
        "atributos/atributos_detail.html",
        {
            "producto": producto,
            "version": version,
            "composicion_publicada": composicion_revision is not None,
            "revision_publicada": revision,
            "candidatos": candidatos,
            "declaraciones": declaraciones,
            "hipotesis": hipotesis,
            "ejecucion": ejecucion,
        },
    )


@login_required
@require_POST
def atributos_solicitar(request, pk):
    """Enqueue the attributes task once composition is published."""
    producto, version = _producto_y_version(request.user, pk)
    revision = _published_revision(
        request.user, version, EjecucionAnalisis.Tipo.COMPOSICION
    )
    if revision is None:
        messages.error(
            request,
            "Los atributos requieren una composición publicada para esta "
            "versión.",
        )
        return redirect("atributos_producto", pk=producto.pk)
    generar_atributos_task.defer(version_id=version.pk)
    messages.success(request, "Solicitud de atributos encolada.")
    return redirect("atributos_producto", pk=producto.pk)
