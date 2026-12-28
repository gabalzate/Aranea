"""URL configuration for the ARANEA project."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from cuentas import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("cuentas.urls")),
    path("productos/", include("productos.urls")),
    path("composicion/", include("composicion.urls")),
    path("atributos/", include("atributos.urls")),
    path("decisiones/", include("decisiones.urls")),
    path("informes/", include("informes.urls")),
    path("ontologia/", include("ontologia.urls")),
    path("evidencia/", include("evidencia.urls")),
    path("validacion/", include("validacion.urls")),
    path("regulatorio/", include("regulatorio.urls")),
    path("cribado/", include("cribado.urls")),
    path("", views.home, name="home"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
