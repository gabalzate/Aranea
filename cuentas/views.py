"""Views for company accounts."""

from django.shortcuts import redirect, render


def home(request):
    """Send customers to their portfolio; keep public and admin entry points."""
    if request.user.is_authenticated and not request.user.is_superuser:
        return redirect("producto_list")
    return render(request, "home.html")
