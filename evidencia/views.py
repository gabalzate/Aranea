"""Tenant-scoped downloads of approved distributor evidence PDFs."""

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_GET

from .models import FichaEvidencia
from .services import render_ficha_pdf


@login_required
@require_GET
def download_ficha(request, pk):
    """Download only the owner's approved, currently valid evidence sheet."""
    ficha = get_object_or_404(
        FichaEvidencia.objects.for_user(request.user).select_related(
            "empresa",
            "revision__ejecucion__version__producto",
        ),
        pk=pk,
    )
    if ficha.estado == FichaEvidencia.Estado.SUSPENDIDA_INVALIDACION:
        return HttpResponse(
            "Esta ficha ha sido suspendida y ya no es válida para distribución.",
            status=410,
        )
    if ficha.estado != FichaEvidencia.Estado.APROBADA_VIGENTE:
        return HttpResponse(
            "La ficha todavía no está aprobada para descarga.",
            status=403,
        )

    pdf = render_ficha_pdf(ficha)
    if ficha.fecha_primera_descarga is None:
        ficha.fecha_primera_descarga = timezone.now()
        ficha.save(update_fields=["fecha_primera_descarga"])
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = (
        f'attachment; filename="ficha-evidencia-{ficha.pk}.pdf"'
    )
    return response
