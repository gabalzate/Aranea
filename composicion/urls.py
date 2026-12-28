"""Tenant-scoped owner routes for composition and improvements."""

from django.urls import path

from . import views

urlpatterns = [
    path("<int:pk>/", views.composicion_producto, name="composicion_producto"),
    path(
        "<int:pk>/solicitar/",
        views.composicion_solicitar,
        name="composicion_solicitar",
    ),
    path("<int:pk>/mejoras/", views.mejoras_producto, name="mejoras_producto"),
    path(
        "<int:pk>/mejoras/solicitar/",
        views.mejoras_solicitar,
        name="mejoras_solicitar",
    ),
]
