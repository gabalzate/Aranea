"""Tenant-scoped owner routes for investment decisions."""

from django.urls import path

from . import views

urlpatterns = [
    path("<int:pk>/", views.decisiones_producto, name="decisiones_producto"),
    path(
        "<int:pk>/registrar/",
        views.decisiones_producto,
        name="decisiones_registrar",
    ),
    path(
        "<int:producto_pk>/solicitudes/<int:pk>/",
        views.solicitud_cribado_detail,
        name="decisiones_solicitud_cribado",
    ),
]
