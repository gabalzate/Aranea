"""Superuser-only admins for analysis and report records."""

from django.contrib import admin

from cuentas.admin import SuperuserOnlyAdminMixin

from .models import (
    Aseveracion,
    EdicionAseveracion,
    EjecucionAnalisis,
    RevisionInforme,
)


@admin.register(EjecucionAnalisis)
class EjecucionAnalisisAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("id", "empresa", "version", "tipo", "estado", "fecha")
    list_filter = ("tipo", "estado", "origen")


@admin.register(Aseveracion)
class AseveracionAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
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
class EdicionAseveracionAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("id", "empresa", "aseveracion", "revisor", "fecha")
    search_fields = ("texto_anterior", "texto_nuevo", "motivo")


@admin.register(RevisionInforme)
class RevisionInformeAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "id",
        "empresa",
        "ejecucion",
        "estado",
        "revisor",
        "fecha_decision",
    )
    list_filter = ("estado",)
