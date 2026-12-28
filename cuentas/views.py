"""Views for company accounts."""

from django.shortcuts import render

from productos.models import Producto


def home(request):
    """Landing page with the company's name and actual product categories."""
    categorias_productos = []
    if request.user.is_authenticated:
        categorias_productos = list(
            dict.fromkeys(
                Producto.objects.for_user(request.user)
                .exclude(categoria="")
                .order_by("pk")
                .values_list("categoria", flat=True)
            )
        )
    return render(
        request,
        "home.html",
        {"categorias_productos": categorias_productos},
    )
