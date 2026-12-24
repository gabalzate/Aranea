"""Milestone recording and read-only operational analytics.

The ORM service is used instead of SQL views so the source-schema limitations
stay explicit. ``Empresa`` has no creation timestamp, so its earliest user's
``date_joined`` is the cohort-date proxy. Companies with only evaluacion/demo
executions are excluded; drafts without an execution have no origin to filter.
``RevisionInforme`` also has no queue-entry timestamp, so review wait is an
upper-bound proxy measured from the execution request, not from actual en_cola.

Only allowlisted counts, rates and cohort dates leave the analytics functions.
Raw motives are classified internally and never returned. Unit-cost and
acervo-reuse indicators are deferred until their source tracking exists. The
Metabase connection and its read-only database role remain server-phase work.
"""

from collections import defaultdict
from datetime import timedelta
from statistics import median
import unicodedata

from django.contrib.auth import get_user_model
from django.db.models import F, Min
from django.utils import timezone

from informes.models import EdicionAseveracion, EjecucionAnalisis, RevisionInforme
from productos.models import Version
from telemetria.models import HitoUso

VENTANA_DIAS = 30
MINIMO_EMPRESAS = 3


def registrar_hito(empresa, tipo, referencia_id, origen="cliente"):
    """Return the first milestone, ignoring later origins and timestamps."""
    hito, _created = HitoUso.objects.get_or_create(
        empresa=empresa,
        tipo=tipo,
        referencia_id=referencia_id,
        defaults={"origen": origen},
    )
    return hito


def _ejecuciones_cliente():
    return EjecucionAnalisis.objects.filter(
        tipo=EjecucionAnalisis.Tipo.DIAGNOSTICO,
        origen=EjecucionAnalisis.Origen.CLIENTE,
    )


def _tasa(numerador, denominador):
    return numerador / denominador if denominador else None


def _mediana(valores):
    return float(median(valores)) if valores else None


def _horas(inicio, fin):
    return (fin - inicio).total_seconds() / 3600


def _altas_cliente():
    """Return company cohort dates, excluding evaluation/demo-only companies."""
    altas = dict(
        get_user_model()
        .objects.values("empresa_id")
        .annotate(primera_alta=Min("date_joined"))
        .values_list("empresa_id", "primera_alta")
    )
    if not altas:
        return {}

    con_cliente = set()
    con_no_cliente = set()
    for empresa_id, origen in EjecucionAnalisis.objects.filter(
        empresa_id__in=altas
    ).values_list("empresa_id", "origen"):
        if origen == EjecucionAnalisis.Origen.CLIENTE:
            con_cliente.add(empresa_id)
        else:
            con_no_cliente.add(empresa_id)
    return {
        empresa_id: fecha
        for empresa_id, fecha in altas.items()
        if empresa_id not in con_no_cliente - con_cliente
    }


def obtener_embudo(*, ahora=None):
    """Return complete weekly cohorts with 30-day draft/diagnosis outcomes."""
    ahora = ahora or timezone.now()
    cohortes = defaultdict(set)
    altas_por_id = {}
    for empresa_id, alta in _altas_cliente().items():
        inicio = alta.date() - timedelta(days=alta.weekday())
        fin_observacion = inicio + timedelta(days=7 + VENTANA_DIAS)
        if fin_observacion > ahora.date():
            continue
        cohortes[inicio].add(empresa_id)
        altas_por_id[empresa_id] = alta

    empresa_ids = set(altas_por_id)
    if not empresa_ids:
        return []

    primeros_borradores = dict(
        Version.objects.filter(empresa_id__in=empresa_ids)
        .values("empresa_id")
        .annotate(primera=Min("fecha"))
        .values_list("empresa_id", "primera")
    )
    primeros_diagnosticos = dict(
        _ejecuciones_cliente()
        .filter(empresa_id__in=empresa_ids)
        .values("empresa_id")
        .annotate(primera=Min("fecha"))
        .values_list("empresa_id", "primera")
    )

    filas = []
    for inicio, miembros in sorted(cohortes.items()):
        if len(miembros) < MINIMO_EMPRESAS:
            continue
        con_borrador = 0
        con_diagnostico = 0
        for empresa_id in miembros:
            alta = altas_por_id[empresa_id]
            borrador = primeros_borradores.get(empresa_id)
            if (
                borrador is not None
                and alta.date() <= borrador <= (alta + timedelta(days=30)).date()
            ):
                con_borrador += 1
            diagnostico = primeros_diagnosticos.get(empresa_id)
            if diagnostico is not None and alta <= diagnostico <= alta + timedelta(days=30):
                con_diagnostico += 1
        total = len(miembros)
        filas.append(
            {
                "cohorte": inicio,
                "empresas": total,
                "con_borrador": con_borrador,
                "con_diagnostico_30_dias": con_diagnostico,
                "tasa_borrador": _tasa(con_borrador, total),
                "tasa_diagnostico_30_dias": _tasa(con_diagnostico, total),
            }
        )
    return filas


def obtener_tiempos_y_cola(*, ahora=None):
    """Return aggregate publication, open-backlog and review-wait durations."""
    ahora = ahora or timezone.now()
    ejecuciones = list(
        _ejecuciones_cliente().values("id", "empresa_id", "fecha", "estado")
    )
    empresa_ids = {row["empresa_id"] for row in ejecuciones}
    if len(empresa_ids) < MINIMO_EMPRESAS:
        return None

    por_id = {row["id"]: row for row in ejecuciones}
    revisiones = list(
        RevisionInforme.objects.filter(
            ejecucion_id__in=por_id,
            fecha_decision__isnull=False,
        ).values("id", "ejecucion_id", "estado", "fecha_decision")
    )
    revisiones.sort(key=lambda row: (row["fecha_decision"], row["id"]))
    primeras_decisiones = {}
    primeras_publicaciones = {}
    for revision in revisiones:
        ejecucion_id = revision["ejecucion_id"]
        primeras_decisiones.setdefault(ejecucion_id, revision)
        if revision["estado"] == RevisionInforme.Estado.PUBLICADA:
            primeras_publicaciones.setdefault(ejecucion_id, revision)

    hasta_publicacion = [
        _horas(por_id[ejecucion_id]["fecha"], revision["fecha_decision"])
        for ejecucion_id, revision in primeras_publicaciones.items()
    ]
    espera_revision = [
        _horas(por_id[ejecucion_id]["fecha"], revision["fecha_decision"])
        for ejecucion_id, revision in primeras_decisiones.items()
    ]
    estados_abiertos = {
        EjecucionAnalisis.Estado.PENDIENTE,
        EjecucionAnalisis.Estado.EJECUTANDO,
    }
    edades_abiertas = [
        _horas(row["fecha"], ahora)
        for row in ejecuciones
        if row["estado"] in estados_abiertos
    ]
    return {
        "empresas": len(empresa_ids),
        "mediana_horas_hasta_publicacion": _mediana(hasta_publicacion),
        "solicitudes_abiertas": len(edades_abiertas),
        "antiguedad_mediana_abiertas_horas": _mediana(edades_abiertas),
        "antiguedad_maxima_abiertas_horas": (
            float(max(edades_abiertas)) if edades_abiertas else None
        ),
        "mediana_horas_espera_revision": _mediana(espera_revision),
    }


def _es_editorial(motivo):
    """Classify only explicit editorial motives; all others are scientific."""
    normalizado = unicodedata.normalize("NFKD", motivo or "")
    normalizado = "".join(
        caracter for caracter in normalizado if not unicodedata.combining(caracter)
    ).lower()
    marcas = (
        "editorial",
        "ortograf",
        "gramatic",
        "redaccion",
        "estilo",
        "formato",
        "tipograf",
        "puntuacion",
        "acentuacion",
    )
    return any(marca in normalizado for marca in marcas)


def obtener_tasa_correccion_devolucion():
    """Return report-level return/correction rates by scientific category."""
    ejecuciones = list(_ejecuciones_cliente().values("id", "empresa_id"))
    empresa_ids = {row["empresa_id"] for row in ejecuciones}
    if len(empresa_ids) < MINIMO_EMPRESAS:
        return None
    por_id = {row["id"]: row for row in ejecuciones}

    revisiones = list(
        RevisionInforme.objects.filter(
            ejecucion_id__in=por_id,
            fecha_decision__isnull=False,
        ).values("id", "ejecucion_id", "estado", "fecha_decision", "motivo")
    )
    revisiones.sort(key=lambda row: (row["fecha_decision"], row["id"]))
    primeras_decisiones = {}
    for revision in revisiones:
        primeras_decisiones.setdefault(revision["ejecucion_id"], revision)

    denominador = len(primeras_decisiones)
    if denominador and len({por_id[ejecucion_id]["empresa_id"] for ejecucion_id in primeras_decisiones}) < MINIMO_EMPRESAS:
        return None

    devueltos = set()
    corregidos_cientificos = set()
    corregidos_editoriales = set()
    cientificos = set()
    editoriales = set()
    for ejecucion_id, revision in primeras_decisiones.items():
        if revision["estado"] == RevisionInforme.Estado.DEVUELTA:
            devueltos.add(ejecucion_id)
            if _es_editorial(revision["motivo"]):
                editoriales.add(ejecucion_id)
            else:
                cientificos.add(ejecucion_id)

    ediciones = (
        EdicionAseveracion.objects.filter(aseveracion__ejecucion_id__in=por_id)
        .annotate(ejecucion_id=F("aseveracion__ejecucion_id"))
        .values("ejecucion_id", "motivo")
    )
    for edicion in ediciones:
        ejecucion_id = edicion["ejecucion_id"]
        if ejecucion_id not in primeras_decisiones:
            continue
        if _es_editorial(edicion["motivo"]):
            corregidos_editoriales.add(ejecucion_id)
            editoriales.add(ejecucion_id)
        else:
            corregidos_cientificos.add(ejecucion_id)
            cientificos.add(ejecucion_id)

    corregidos = corregidos_cientificos | corregidos_editoriales
    return {
        "empresas": len(empresa_ids),
        "informes_con_decision": denominador,
        "informes_devueltos": len(devueltos),
        "informes_corregidos": len(corregidos),
        "informes_cientificos": len(cientificos),
        "informes_editoriales": len(editoriales),
        "tasa_devolucion": _tasa(len(devueltos), denominador),
        "tasa_cientifica": _tasa(len(cientificos), denominador),
        "tasa_editorial": _tasa(len(editoriales), denominador),
    }
