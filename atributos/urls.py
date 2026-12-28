"""Tenant-scoped owner routes for attributes and declarations."""

from django.urls import path

from . import views

urlpatterns = [
    path("<int:pk>/", views.atributos_producto, name="atributos_producto"),
    path(
        "<int:pk>/solicitar/",
        views.atributos_solicitar,
        name="atributos_solicitar",
    ),
]
