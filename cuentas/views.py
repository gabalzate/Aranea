"""Views for company accounts."""

from django.shortcuts import render


def home(request):
    """Landing page; shows the user's company name when logged in."""
    return render(request, "home.html")
