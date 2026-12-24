"""Superuser-only approval and invalidation of evidence sheets."""

from django.contrib import admin, messages

from cuentas.admin import SuperuserOnlyAdminMixin

from .models import FichaEvidencia


@admin.register(FichaEvidencia)
class FichaEvidenciaAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "id",
        "empresa",
        "revision",
        "estado",
        "aprobada_por",
        "fecha_aprobacion",
        "fecha_primera_descarga",
    )
    list_filter = ("estado",)
    search_fields = ("empresa__nombre", "revision__ejecucion__version__producto__nombre")
    readonly_fields = (
        "estado",
        "aprobada_por",
        "fecha_aprobacion",
        "fecha_primera_descarga",
    )
    actions = ("aprobar_fichas", "suspender_fichas")

    @admin.action(description="Aprobar las fichas seleccionadas para distribución")
    def aprobar_fichas(self, request, queryset):
        approved = 0
        for ficha in queryset:
            try:
                ficha.approve(request.user)
            except ValueError:
                self.message_user(
                    request,
                    f"La ficha #{ficha.pk} no está en revisión y no puede aprobarse.",
                    messages.ERROR,
                )
            else:
                approved += 1
        if approved:
            self.message_user(
                request,
                f"Fichas aprobadas: {approved}.",
                messages.SUCCESS,
            )

    @admin.action(description="Suspender las fichas seleccionadas por invalidación")
    def suspender_fichas(self, request, queryset):
        suspended = 0
        for ficha in queryset:
            try:
                ficha.suspend()
            except ValueError:
                self.message_user(
                    request,
                    f"La ficha #{ficha.pk} no está aprobada y vigente; no puede suspenderse.",
                    messages.ERROR,
                )
            else:
                suspended += 1
        if suspended:
            self.message_user(
                request,
                f"Fichas suspendidas: {suspended}. La descarga quedó bloqueada.",
                messages.SUCCESS,
            )
