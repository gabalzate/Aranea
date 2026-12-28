"""Tenant-scoped owner routes for the INVIMA process advisor."""

from django.urls import path

from . import views

urlpatterns = [
    path(
        "<int:producto_pk>/",
        views.asesor_invima,
        name="asesor_invima",
    ),
]
