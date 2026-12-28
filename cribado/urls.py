"""Superuser-only routes for the DatosCol screening desk."""

from django.urls import path

from . import views

urlpatterns = [
    path("", views.mesa_cribado, name="cribado_mesa"),
    path(
        "solicitudes/<int:pk>/exportar/",
        views.solicitud_exportar,
        name="cribado_exportar",
    ),
    path(
        "solicitudes/<int:pk>/importar/",
        views.solicitud_importar,
        name="cribado_importar",
    ),
]
