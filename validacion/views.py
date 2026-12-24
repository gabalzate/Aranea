"""Read-only, tenant-scoped laboratory validation pages."""

from django.contrib.auth.decorators import login_required
from django.http import FileResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from .models import Muestra


@login_required
@require_GET
def muestra_list(request):
    """List only samples belonging to the authenticated owner's company."""
    muestras = Muestra.objects.for_user(request.user).select_related(
        "laboratorio", "version__producto"
    )
    return render(request, "validacion/muestra_list.html", {"muestras": muestras})


@login_required
@require_GET
def muestra_detail(request, pk):
    """Show one sample only when it belongs to the owner's company."""
    muestra = get_object_or_404(
        Muestra.objects.for_user(request.user).select_related(
            "laboratorio", "version__producto"
        ),
        pk=pk,
    )
    return render(request, "validacion/muestra_detail.html", {"muestra": muestra})


@login_required
@require_GET
def muestra_informe(request, pk):
    """Serve a loaded report through the same tenant isolation as its sample."""
    muestra = get_object_or_404(
        Muestra.objects.for_user(request.user), pk=pk
    )
    if not muestra.informe_pdf or muestra.estado not in {
        Muestra.Estado.INFORME_CARGADO,
        Muestra.Estado.VERIFICADO,
    }:
        return get_object_or_404(Muestra.objects.none())
    return FileResponse(
        muestra.informe_pdf.open("rb"),
        content_type="application/pdf",
        filename=f"informe-muestra-{muestra.pk}.pdf",
    )
