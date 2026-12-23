"""Superuser-only model admins for the cuentas app.

Company users must never browse other companies' rows, so admin access is
not delegated to per-user permissions at all: only DatosCol staff
(superusers created with `createsuperuser`) may use the cuentas admin.
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Empresa, Usuario


class SuperuserOnlyAdminMixin:
    """Restrict a ModelAdmin to superusers (DatosCol staff)."""

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_add_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(Empresa)
class EmpresaAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("nombre", "categoria")
    search_fields = ("nombre",)


@admin.register(Usuario)
class UsuarioAdmin(SuperuserOnlyAdminMixin, UserAdmin):
    list_display = ("username", "empresa", "is_staff", "is_active")
    list_filter = UserAdmin.list_filter + ("empresa",)
    search_fields = ("username",)
    fieldsets = UserAdmin.fieldsets + (("Company", {"fields": ("empresa",)}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Company", {"fields": ("empresa",)}),)
