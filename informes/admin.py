"""Superuser-only admins for analysis and report records."""

from django.contrib import admin

from cuentas.admin import SuperuserOnlyAdminMixin

from .models import (
    Aseveracion,
    EdicionAseveracion,
    EjecucionAnalisis,
    RevisionInforme,
)


class HistoricoAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    """El piloto no se modifica ni se selecciona desde el admin genérico."""

    def get_queryset(self, request):
        ruta = {
            EjecucionAnalisis: 'piloto',
            Aseveracion: 'ejecucion__piloto',
            RevisionInforme: 'ejecucion__piloto',
            EdicionAseveracion: 'aseveracion__ejecucion__piloto',
        }[self.model]
        return super().get_queryset(request).filter(**{ruta + '__isnull': True})

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'ejecucion':
            kwargs['queryset'] = EjecucionAnalisis.objects.filter(piloto__isnull=True)
        elif db_field.name == 'aseveracion':
            kwargs['queryset'] = Aseveracion.objects.filter(ejecucion__piloto__isnull=True)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == 'apoyos':
            kwargs['queryset'] = Aseveracion.objects.filter(ejecucion__piloto__isnull=True)
        return super().formfield_for_manytomany(db_field, request, **kwargs)


@admin.register(EjecucionAnalisis)
class EjecucionAnalisisAdmin(HistoricoAdmin):
    list_display = ("id", "empresa", "version", "tipo", "estado", "fecha")
    list_filter = ("tipo", "estado", "origen")


@admin.register(Aseveracion)
class AseveracionAdmin(HistoricoAdmin):
    list_display = (
        "id",
        "empresa",
        "ejecucion",
        "procedencia",
        "certeza",
        "verificacion",
    )
    list_filter = ("procedencia", "certeza", "verificacion")
    search_fields = ("texto", "fuente_titulo")


@admin.register(EdicionAseveracion)
class EdicionAseveracionAdmin(HistoricoAdmin):
    list_display = ("id", "empresa", "aseveracion", "revisor", "fecha")
    search_fields = ("texto_anterior", "texto_nuevo", "motivo")


@admin.register(RevisionInforme)
class RevisionInformeAdmin(HistoricoAdmin):
    list_display = (
        "id",
        "empresa",
        "ejecucion",
        "estado",
        "revisor",
        "fecha_decision",
    )
    list_filter = ("estado",)
