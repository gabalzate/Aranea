"""Milestone recording and read-only operational analytics.

The ORM services and ``analytics.*`` SQL views keep the source-schema
limitations explicit. ``Empresa`` has no creation timestamp, so its earliest user's
``date_joined`` is the cohort-date proxy. Companies with only evaluacion/demo
executions are excluded; drafts without an execution have no origin to filter.
``RevisionInforme`` also has no queue-entry timestamp, so review wait is an
upper-bound proxy measured from the execution request, not from actual en_cola.

Only allowlisted counts, rates and cohort dates leave the analytics functions.
Raw motives are classified internally and never returned. Unit costs use COP
without currency conversion; unknown amount components are reported separately
and estimated amounts are identified. Acervo reuse covers first-approved
diagnoses and keeps pending elements outside the reuse denominator. The
The migration-owned views mirror these functions; live Metabase server
validation remains deployment work.
"""

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from statistics import median
import unicodedata

from django.contrib.auth import get_user_model
from django.db.models import F, Min
from django.utils import timezone

from informes.models import EdicionAseveracion, EjecucionAnalisis, RevisionInforme
from productos.models import Version
from telemetria.models import (
    HitoUso,
    IntentoCosto,
    ResolucionElemento,
    TrabajoRevision,
)

VENTANA_DIAS = 30
MINIMO_EMPRESAS = 3
TARIFA_REVISION_HORA = Decimal("90000")


def registrar_hito(empresa, tipo, referencia_id, origen="cliente"):
    """Return the first milestone, ignoring later origins and timestamps."""
    hito, _created = HitoUso.objects.get_or_create(
        empresa=empresa,
        tipo=tipo,
        referencia_id=referencia_id,
        defaults={"origen": origen},
    )
    return hito


def registrar_costo_intento(
    ejecucion,
    *,
    intento,
    costo_api=None,
    costo_compute=None,
    moneda="COP",
    origen=None,
    estimado=False,
    tokens_entrada=None,
    tokens_salida=None,
    tokens_totales=None,
    duracion_ms=None,
    parcial=None,
):
    """Create or reconcile the single cost row for one real execution attempt."""
    if isinstance(intento, bool) or not isinstance(intento, int) or intento < 1:
        raise ValueError("Attempt number must be a positive integer.")
    for amount in (costo_api, costo_compute):
        if amount is not None and Decimal(amount) < 0:
            raise ValueError("Cost amounts cannot be negative.")
    # Billing-only reconciliation must leave research measurements intact.
    measurements = {}
    if parcial is not None:
        measurements = {
            "tokens_entrada": tokens_entrada,
            "tokens_salida": tokens_salida,
            "tokens_totales": tokens_totales,
            "duracion_ms": duracion_ms,
            "parcial": parcial,
        }
    return IntentoCosto.objects.update_or_create(
        ejecucion=ejecucion,
        intento=intento,
        defaults={
            "empresa": ejecucion.empresa,
            "costo_api": costo_api,
            "costo_compute": costo_compute,
            "moneda": moneda,
            "origen": origen or ejecucion.origen,
            "estimado": estimado,
            **measurements,
        },
    )[0]


def registrar_trabajo_revision(revision, minutos, *, origen=None):
    """Append active reviewer minutes; queue time is never included."""
    if isinstance(minutos, bool) or not isinstance(minutos, int) or minutos < 1:
        raise ValueError("Reviewer minutes must be a positive integer.")
    return TrabajoRevision.objects.create(
        empresa=revision.empresa,
        revision=revision,
        minutos=minutos,
        origen=origen or revision.ejecucion.origen,
    )


def registrar_resolucion_elemento(ejecucion, *, tipo, elemento_id, resultado):
    """Create or update one request-time acervo outcome without retry duplicates."""
    if tipo not in ResolucionElemento.Tipo.values:
        raise ValueError("Unknown resolution element type.")
    if resultado not in ResolucionElemento.Resultado.values:
        raise ValueError("Unknown acervo resolution result.")
    if (
        isinstance(elemento_id, bool)
        or not isinstance(elemento_id, int)
        or elemento_id < 1
    ):
        raise ValueError("Element ID must be a positive integer.")
    return ResolucionElemento.objects.update_or_create(
        ejecucion=ejecucion,
        tipo=tipo,
        elemento_id=elemento_id,
        defaults={"empresa": ejecucion.empresa, "resultado": resultado},
    )[0]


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


def _cohorte(ejecuciones):
    """Restrict an optional execution queryset/iterable to client diagnoses."""
    if ejecuciones is None:
        queryset = EjecucionAnalisis.objects.all()
    elif hasattr(ejecuciones, "filter"):
        queryset = ejecuciones
    else:
        ids = [getattr(item, "pk", item) for item in ejecuciones]
        queryset = EjecucionAnalisis.objects.filter(pk__in=ids)
    return queryset.filter(
        tipo=EjecucionAnalisis.Tipo.DIAGNOSTICO,
        origen=EjecucionAnalisis.Origen.CLIENTE,
    )


def _diagnosticos_aprobados(ejecuciones=None):
    return _cohorte(ejecuciones).filter(
        revisiones__estado=RevisionInforme.Estado.PUBLICADA,
        revisiones__fecha_decision__isnull=False,
    ).distinct()


def costo_por_diagnostico_aprobado(ejecuciones=None):
    """Return COP work per distinct approved diagnosis in a closed cohort.

    Closed means a terminal, dated review decision. All attempt costs and active
    review minutes in that cohort enter the numerator, including returned or
    otherwise unapproved work. Unknown amount components do not become zero in
    coverage reporting. No exchange-rate assumption is made: non-COP rows are
    rejected until a conversion basis is configured.
    """
    cerradas = list(
        _cohorte(ejecuciones)
        .filter(
            revisiones__estado__in=(
                RevisionInforme.Estado.DEVUELTA,
                RevisionInforme.Estado.PUBLICADA,
                RevisionInforme.Estado.SUSTITUIDA,
                RevisionInforme.Estado.INVALIDADA,
            ),
            revisiones__fecha_decision__isnull=False,
        )
        .distinct()
        .values("id")
    )
    ejecucion_ids = {row["id"] for row in cerradas}
    intentos = list(
        IntentoCosto.objects.filter(
            ejecucion_id__in=ejecucion_ids,
            origen=HitoUso.Origen.CLIENTE,
        ).values(
            "costo_api", "costo_compute", "moneda", "estimado"
        )
    )
    if any(row["moneda"] != "COP" for row in intentos):
        raise ValueError("Unit-cost analytics currently require COP amounts.")

    total = Decimal("0.00")
    estimado = Decimal("0.00")
    faltantes = 0
    for row in intentos:
        for field in ("costo_api", "costo_compute"):
            amount = row[field]
            if amount is None:
                faltantes += 1
                continue
            total += amount
            if row["estimado"]:
                estimado += amount

    minutos = sum(
        TrabajoRevision.objects.filter(
            revision__ejecucion_id__in=ejecucion_ids,
            origen=HitoUso.Origen.CLIENTE,
        ).values_list("minutos", flat=True)
    )
    total += Decimal(minutos) * TARIFA_REVISION_HORA / Decimal("60")
    aprobados = _diagnosticos_aprobados(
        EjecucionAnalisis.objects.filter(pk__in=ejecucion_ids)
    ).count()
    total = total.quantize(Decimal("0.01"))
    return {
        "moneda": "COP",
        "solicitudes_cerradas": len(ejecucion_ids),
        "diagnosticos_aprobados": aprobados,
        "costo_total": total,
        "costo_unitario": (
            (total / aprobados).quantize(Decimal("0.01")) if aprobados else None
        ),
        "proporcion_estimada": float(estimado / total) if total else None,
        "importes_faltantes": faltantes,
    }


def reuso_acervo(ejecuciones=None):
    """Return three aggregate reuse series for first-approved diagnoses.

    Each execution is counted once even if approval was recorded repeatedly.
    The cohort itself is the aggregate breakdown and is suppressed below three
    companies. Pending elements have counts but never enter the denominator.
    """
    aprobadas = list(_diagnosticos_aprobados(ejecuciones).values("id", "empresa_id"))
    empresa_ids = {row["empresa_id"] for row in aprobadas}
    if len(empresa_ids) < MINIMO_EMPRESAS:
        return None
    ejecucion_ids = {row["id"] for row in aprobadas}
    resoluciones = ResolucionElemento.objects.filter(ejecucion_id__in=ejecucion_ids)

    resultado = {
        "empresas": len(empresa_ids),
        "diagnosticos_aprobados": len(ejecucion_ids),
    }
    for tipo, plural in (
        (ResolucionElemento.Tipo.OPERACION, "operaciones"),
        (ResolucionElemento.Tipo.COMPUESTO, "compuestos"),
        (ResolucionElemento.Tipo.REFERENCIA, "referencias"),
    ):
        conteos = {
            categoria: resoluciones.filter(tipo=tipo, resultado=categoria).count()
            for categoria in ResolucionElemento.Resultado.values
        }
        denominador = sum(
            conteos[categoria]
            for categoria in (
                ResolucionElemento.Resultado.ACERVO,
                ResolucionElemento.Resultado.NUEVO,
                ResolucionElemento.Resultado.MIXTO,
            )
        )
        resultado[plural] = {
            "acervo": conteos[ResolucionElemento.Resultado.ACERVO],
            "nuevo": conteos[ResolucionElemento.Resultado.NUEVO],
            "mixto": conteos[ResolucionElemento.Resultado.MIXTO],
            "pendientes": conteos[ResolucionElemento.Resultado.PENDIENTE],
            "tasa_reuso": _tasa(
                conteos[ResolucionElemento.Resultado.ACERVO], denominador
            ),
        }
    return resultado
