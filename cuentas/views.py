"""Views for company accounts."""

from django.shortcuts import redirect, render

from informes.motor import estado_motor


def home(request):
    """Send customers to their portfolio; keep public and admin entry points."""
    if request.user.is_authenticated and not request.user.is_superuser:
        return redirect("producto_list")
    context = {"motor": estado_motor()} if request.user.is_superuser else {}
    return render(request, "home.html", context)
