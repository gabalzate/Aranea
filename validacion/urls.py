"""Routes for owner laboratory validation pages."""

from django.urls import path

from . import views

urlpatterns = [
    path("", views.muestra_list, name="validacion_muestras"),
    path(
        "muestras/<int:pk>/",
        views.muestra_detail,
        name="validacion_muestra_detail",
    ),
    path(
        "muestras/<int:pk>/informe/",
        views.muestra_informe,
        name="validacion_muestra_informe",
    ),
]
