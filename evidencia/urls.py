"""Routes for distributor evidence downloads."""

from django.urls import path

from . import views

urlpatterns = [
    path(
        "fichas/<int:pk>/descargar/",
        views.download_ficha,
        name="ficha_evidencia_download",
    ),
]
