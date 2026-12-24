"""Superuser-only administration for the shared structured acervo."""

from django.contrib import admin

from .governance import guardar_borrador
from .models import (
    CajaBusqueda,
    Compuesto,
    Concepto,
    Contradiccion,
    ControlRedocking,
    Diana,
    Estructura3D,
    EstructuraDiana,
    FamiliaCompuesto,
    MetodoCribado,
    MotivoExclusion,
    NormaAplicable,
    OrigenCompuesto,
    ParametroRango,
    PreguntaCompetencia,
    Propuesta,
    Referencia,
    Relacion,
    Sinonimo,
    TipoOperacion,
    TransformacionCompuesto,
    VersionOntologia,
)


class SuperuserOnlyAdminMixin:
    """Restrict every model admin action to DatosCol superusers."""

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


class AcervoAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    """Base admin for shared records; tenant permissions never apply."""


@admin.register(TipoOperacion)
class TipoOperacionAdmin(AcervoAdmin):
    list_display = ("nombre",)
    search_fields = ("nombre", "efectos_esperados", "parametros_descriptivos")


@admin.register(Compuesto)
class CompuestoAdmin(AcervoAdmin):
    list_display = ("nombre", "pubchem_id", "masa", "torsiones")
    search_fields = ("nombre", "pubchem_id", "smiles")


@admin.register(FamiliaCompuesto)
class FamiliaCompuestoAdmin(AcervoAdmin):
    list_display = ("nombre",)
    search_fields = ("nombre", "criterio_pertenencia")
    filter_horizontal = ("compuestos",)


@admin.register(Estructura3D)
class Estructura3DAdmin(AcervoAdmin):
    list_display = ("compuesto", "fuente", "metodo_obtencion", "estado_verificacion")
    list_filter = ("estado_verificacion",)
    search_fields = ("compuesto__nombre", "fuente", "metodo_obtencion")


@admin.register(OrigenCompuesto)
class OrigenCompuestoAdmin(AcervoAdmin):
    list_display = ("nombre",)
    search_fields = ("nombre", "condiciones_necesarias")


@admin.register(TransformacionCompuesto)
class TransformacionCompuestoAdmin(AcervoAdmin):
    list_display = ("tipo", "compuesto_origen", "compuesto_destino")
    list_filter = ("tipo",)
    search_fields = ("compuesto_origen__nombre", "compuesto_destino__nombre")


@admin.register(Diana)
class DianaAdmin(AcervoAdmin):
    list_display = ("nombre", "compartimento")
    search_fields = ("nombre", "funcion", "compartimento", "motivo_eleccion")


@admin.register(EstructuraDiana)
class EstructuraDianaAdmin(AcervoAdmin):
    list_display = ("diana", "pdb_id", "resolucion", "ligando_cocristalizado")
    search_fields = ("diana__nombre", "pdb_id", "ligando_cocristalizado")


@admin.register(CajaBusqueda)
class CajaBusquedaAdmin(AcervoAdmin):
    list_display = ("estructura", "lado")
    search_fields = ("estructura__diana__nombre", "estructura__pdb_id")


@admin.register(ControlRedocking)
class ControlRedockingAdmin(AcervoAdmin):
    list_display = (
        "estructura",
        "rmsd",
        "veredicto",
        "acierta_primera_propuesta",
    )
    list_filter = ("veredicto", "acierta_primera_propuesta")
    search_fields = ("estructura__diana__nombre", "estructura__pdb_id")


@admin.register(MetodoCribado)
class MetodoCribadoAdmin(AcervoAdmin):
    list_display = ("software", "version")
    search_fields = ("software", "version", "funciones_puntuacion")


@admin.register(MotivoExclusion)
class MotivoExclusionAdmin(AcervoAdmin):
    list_display = ("tipo",)
    search_fields = ("tipo", "explicacion")


@admin.register(NormaAplicable)
class NormaAplicableAdmin(AcervoAdmin):
    list_display = ("norma", "articulo", "umbral", "tarifa")
    search_fields = ("norma", "articulo", "condicion", "umbral")


@admin.register(Referencia)
class ReferenciaAdmin(AcervoAdmin):
    list_display = ("cita", "doi", "pmid", "estado_verificacion")
    list_filter = ("estado_verificacion",)
    search_fields = ("doi", "pmid", "identificador_oficial", "cita")


@admin.register(ParametroRango)
class ParametroRangoAdmin(AcervoAdmin):
    list_display = (
        "nombre_parametro",
        "unidad",
        "valor_min",
        "valor_max",
        "vigencia",
        "aprobado",
    )
    list_filter = ("aprobado",)
    search_fields = ("nombre_parametro", "fuente", "condiciones_aplicacion")


@admin.register(VersionOntologia)
class VersionOntologiaAdmin(AcervoAdmin):
    list_display = ("numero", "fecha", "estado")
    list_filter = ("estado",)
    readonly_fields = ("estado", "revisores")
    search_fields = ("cambios",)


class DraftAdminMixin:
    """Route admin writes through the same draft governance as services."""

    def save_model(self, request, obj, form, change):
        guardar_borrador(obj)


@admin.register(Concepto)
class ConceptoAdmin(DraftAdminMixin, AcervoAdmin):
    list_display = ("nombre", "tipo", "estado", "version", "padre")
    list_filter = ("estado", "tipo")
    exclude = ("estado", "version")
    search_fields = (
        "nombre",
        "nombre_canonico_en",
        "chebi_id",
        "foodon_id",
        "po2_id",
        "uniprot_id",
        "pdb_id",
        "sinonimos__termino",
    )


@admin.register(Sinonimo)
class SinonimoAdmin(AcervoAdmin):
    list_display = ("termino", "idioma", "concepto")
    list_filter = ("idioma",)
    search_fields = ("termino", "concepto__nombre")


@admin.register(Relacion)
class RelacionAdmin(DraftAdminMixin, AcervoAdmin):
    list_display = ("concepto_origen", "tipo", "concepto_destino", "version")
    exclude = ("version",)
    search_fields = (
        "concepto_origen__nombre",
        "concepto_destino__nombre",
        "tipo",
    )


@admin.register(Propuesta)
class PropuestaAdmin(AcervoAdmin):
    list_display = (
        "termino",
        "contador_apariciones",
        "productos_distintos",
        "estado",
    )
    list_filter = ("estado",)
    search_fields = ("termino", "definicion_sugerida", "conceptos_cercanos")


@admin.register(Contradiccion)
class ContradiccionAdmin(AcervoAdmin):
    list_display = ("aseveracion_a_id", "aseveracion_b_id", "estado")
    list_filter = ("estado",)


@admin.register(PreguntaCompetencia)
class PreguntaCompetenciaAdmin(AcervoAdmin):
    list_display = ("pregunta", "respuesta_esperada")
    search_fields = ("pregunta", "respuesta_esperada")
