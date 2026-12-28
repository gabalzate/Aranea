"""Owner-facing INVIMA process advisor screen (plan §3.12).

The view requires a logged-in company user and resolves the product through
``Producto.objects.for_user(request.user)``, so a URL of another company
returns 404. The advisor is orientation, not legal advice.
"""

from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from productos.models import Producto

from .services import ruta_regulatoria


@login_required
@require_GET
def asesor_invima(request, producto_pk):
    """Render the INVIMA orientation route for one company product."""
    producto = get_object_or_404(
        Producto.objects.for_user(request.user), pk=producto_pk
    )
    return render(
        request,
        "regulatorio/asesor_invima.html",
        ruta_regulatoria(producto),
    )
