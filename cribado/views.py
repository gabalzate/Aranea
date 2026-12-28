"""Superuser-only DatosCol screening desk pages and actions."""

from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import content_disposition_header
from django.views.decorators.http import require_GET, require_POST

from .models import ParCribado, SolicitudCribado
from .services import exportar_paquete, importar_resultados


def superuser_required(view):
    """Allow DatosCol superusers; authenticated company users receive 403."""

    @wraps(view)
    def check_superuser(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return login_required(check_superuser)


@superuser_required
@require_GET
def mesa_cribado(request):
    """List every screening request and its imported pairs."""
    solicitudes = list(
        SolicitudCribado.objects.select_related(
            "empresa", "version__producto"
        )
        .prefetch_related("pares")
        .order_by("-fecha", "-pk")
    )
    return render(
        request,
        "cribado/mesa_cribado.html",
        {"solicitudes": solicitudes},
    )


@superuser_required
@require_POST
def solicitud_exportar(request, pk):
    """Download the screening package ZIP and mark the request exported."""
    solicitud = get_object_or_404(
        SolicitudCribado.objects.select_related("version"), pk=pk
    )
    try:
        archive = exportar_paquete(solicitud)
    except ValueError as exc:
        messages.error(request, str(exc))
        return redirect("cribado_mesa")
    response = HttpResponse(archive, content_type="application/zip")
    response["Content-Disposition"] = content_disposition_header(
        as_attachment=True, filename=f"{solicitud.package_id}.zip"
    )
    return response


@superuser_required
@require_POST
def solicitud_importar(request, pk):
    """Import one CSV or JSON result delivery with validation and idempotency."""
    solicitud = get_object_or_404(
        SolicitudCribado.objects.select_related("version"), pk=pk
    )
    uploaded = request.FILES.get("archivo") or request.FILES.get("resultados")
    if uploaded is None:
        messages.error(
            request, "Selecciona un archivo CSV o JSON de resultados."
        )
        return redirect("cribado_mesa")
    try:
        created = importar_resultados(solicitud, uploaded.read())
    except ValueError as exc:
        messages.error(request, f"No se importaron los resultados: {exc}")
        return redirect("cribado_mesa")
    label = "par nuevo" if created == 1 else "pares nuevos"
    messages.success(
        request, f"Resultados importados: {created} {label}."
    )
    return redirect("cribado_mesa")
