"""URL configuration for the ARANEA project."""

from django.contrib import admin
from django.urls import include, path

from cuentas import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("cuentas.urls")),
    path("productos/", include("productos.urls")),
    path("informes/", include("informes.urls")),
    path("evidencia/", include("evidencia.urls")),
    path("", views.home, name="home"),
]
