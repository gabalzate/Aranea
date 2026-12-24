"""Superuser-only laboratory registry and measured-result actions."""

from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.html import format_html
from django.views.decorators.http import require_http_methods

from cuentas.admin import SuperuserOnlyAdminMixin

from .forms import InformeLaboratorioForm, ResultadoAnaliticoForm
from .models import Laboratorio, Muestra, ResultadoAnalitico
from .services import registrar_resultado_medido


@admin.register(Laboratorio)
class LaboratorioAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("nombre", "alcance")
    search_fields = ("nombre", "alcance", "metodos_acreditados")


@admin.register(Muestra)
class MuestraAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "id",
        "empresa",
        "version",
        "lote",
        "laboratorio",
        "estado",
        "acciones_de_laboratorio",
    )
    list_filter = ("estado", "laboratorio")
    search_fields = ("lote", "empresa__nombre", "version__producto__nombre")
    readonly_fields = ("estado",)
    exclude = ("informe_pdf",)
    actions = ("marcar_enviadas",)

    @admin.action(description="Marcar las muestras seleccionadas como enviadas")
    def marcar_enviadas(self, request, queryset):
        sent = 0
        for muestra in queryset:
            try:
                muestra.transition_to(Muestra.Estado.ENVIADA)
            except ValueError:
                self.message_user(
                    request,
                    f"La muestra #{muestra.pk} no está solicitada; no puede marcarse como enviada.",
                    messages.ERROR,
                )
            else:
                sent += 1
        if sent:
            self.message_user(
                request, f"Muestras marcadas como enviadas: {sent}.", messages.SUCCESS
            )

    def acciones_de_laboratorio(self, muestra):
        upload_url = reverse(
            "admin:validacion_muestra_cargar_informe", args=[muestra.pk]
        )
        result_url = reverse(
            "admin:validacion_muestra_registrar_resultado", args=[muestra.pk]
        )
        return format_html(
            '<a href="{}">Cargar informe</a> | <a href="{}">Registrar resultado</a>',
            upload_url,
            result_url,
        )

    acciones_de_laboratorio.short_description = "Acciones"

    def get_urls(self):
        custom_urls = [
            path(
                "<int:object_id>/cargar-informe/",
                self.admin_site.admin_view(
                    require_http_methods(["GET", "POST"])(self.cargar_informe_view)
                ),
                name="validacion_muestra_cargar_informe",
            ),
            path(
                "<int:object_id>/registrar-resultado/",
                self.admin_site.admin_view(
                    require_http_methods(["GET", "POST"])(
                        self.registrar_resultado_view
                    )
                ),
                name="validacion_muestra_registrar_resultado",
            ),
        ]
        return custom_urls + super().get_urls()

    def _muestra_for_superuser(self, request, object_id):
        if not request.user.is_superuser:
            raise PermissionDenied
        return get_object_or_404(Muestra, pk=object_id)

    def _action_context(self, request, muestra, form, title):
        return {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "muestra": muestra,
            "form": form,
            "title": title,
        }

    def cargar_informe_view(self, request, object_id):
        muestra = self._muestra_for_superuser(request, object_id)
        form = InformeLaboratorioForm(request.POST or None, request.FILES or None)
        if request.method == "POST" and form.is_valid():
            try:
                muestra.load_report(form.cleaned_data["archivo"])
            except ValueError as exc:
                form.add_error(None, str(exc))
            else:
                self.message_user(
                    request, "Informe del laboratorio cargado.", messages.SUCCESS
                )
                return redirect("admin:validacion_muestra_change", muestra.pk)
        return TemplateResponse(
            request,
            "admin/validacion/muestra/cargar_informe.html",
            self._action_context(request, muestra, form, "Cargar informe del laboratorio"),
        )

    def registrar_resultado_view(self, request, object_id):
        muestra = self._muestra_for_superuser(request, object_id)
        form = ResultadoAnaliticoForm(request.POST or None)
        if request.method == "POST" and form.is_valid():
            try:
                registrar_resultado_medido(muestra, **form.cleaned_data)
            except ValueError as exc:
                form.add_error(None, str(exc))
            else:
                self.message_user(
                    request,
                    "Resultado registrado y aseveración medida enviada a revisión.",
                    messages.SUCCESS,
                )
                return redirect("admin:validacion_muestra_change", muestra.pk)
        return TemplateResponse(
            request,
            "admin/validacion/muestra/registrar_resultado.html",
            self._action_context(request, muestra, form, "Registrar resultado analítico"),
        )


@admin.register(ResultadoAnalitico)
class ResultadoAnaliticoAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("id", "empresa", "muestra", "analito", "valor", "unidad", "metodo")
    search_fields = ("analito", "muestra__lote", "empresa__nombre")
    readonly_fields = ("procedencia",)

    def has_add_permission(self, request):
        return False
