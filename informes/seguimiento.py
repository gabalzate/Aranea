"""Bounded, superuser-only product overview queries."""

from django.core.paginator import Paginator
from django.db.models import F, Prefetch

from productos.models import Producto, Version

from .models import EjecucionAnalisis, RevisionInforme


def solicitudes_en_espera(numero_pagina):
    """Include submitted versions even when a newer draft exists."""
    estados = EjecucionAnalisis.Estado
    solicitudes = (
        EjecucionAnalisis.objects.filter(
            tipo=EjecucionAnalisis.Tipo.DIAGNOSTICO,
            estado__in=(estados.PENDIENTE, estados.EJECUTANDO),
            empresa_id=F("version__empresa_id"),
            version__empresa_id=F("version__producto__empresa_id"),
        )
        .select_related("empresa", "version__producto")
        .only("estado", "empresa__nombre", "version__numero", "version__producto__nombre")
        .order_by("-fecha", "-pk")
    )
    return Paginator(solicitudes, 30).get_page(numero_pagina)


def productos_registrados(numero_pagina):
    # Each sliced Prefetch keeps at most one child per parent, not one per page.
    revisiones = (
        RevisionInforme.objects.filter(empresa_id=F("ejecucion__empresa_id"))
        .only("ejecucion_id", "estado")
        .order_by("-pk")[:1]
    )
    diagnosticos = (
        EjecucionAnalisis.objects.filter(
            tipo=EjecucionAnalisis.Tipo.DIAGNOSTICO,
            empresa_id=F("version__empresa_id"),
        )
        .only("version_id", "estado")
        .prefetch_related(Prefetch("revisiones", revisiones, to_attr="ultima_revision"))
        .order_by("-fecha", "-pk")[:1]
    )
    versiones = (
        Version.objects.filter(empresa_id=F("producto__empresa_id"))
        .only("producto_id", "numero", "estado")
        .prefetch_related(
            Prefetch("ejecuciones_analisis", diagnosticos, to_attr="ultimo_diagnostico")
        )
        .order_by("-numero", "-pk")[:1]
    )
    productos = (
        Producto.objects.select_related("empresa")
        .only("nombre", "empresa__nombre")
        .prefetch_related(Prefetch("versiones", versiones, to_attr="ultima_version"))
        .order_by("-pk")
    )
    return Paginator(productos, 30).get_page(numero_pagina)
