"""Governance services for draft, recurrence, and certification rules."""

from copy import copy

from django.db import transaction
from django.db.models import Max, Q

from .models import (
    AparicionPropuesta,
    Concepto,
    PreguntaCompetencia,
    Propuesta,
    Relacion,
    Sinonimo,
    VersionOntologia,
)


class ErrorCertificacion(Exception):
    """Report a certification rule violation."""


@transaction.atomic
def obtener_o_crear_version_candidata():
    """Return the latest open candidate version, creating one if needed."""
    candidata = (
        VersionOntologia.objects.filter(estado=VersionOntologia.Estado.CANDIDATA)
        .order_by("-numero")
        .first()
    )
    if candidata is not None:
        return candidata

    ultimo_numero = VersionOntologia.objects.aggregate(maximo=Max("numero"))["maximo"]
    return VersionOntologia.objects.create(
        numero=(ultimo_numero or 0) + 1,
        cambios="Cambios pendientes de certificación.",
    )


def guardar_borrador(instancia, cambios=None):
    """Save a Concepto or Relacion as a draft without altering active records."""
    if not isinstance(instancia, (Concepto, Relacion)):
        raise TypeError("Solo los conceptos y relaciones admiten borradores.")

    sinonimos = []
    if instancia.pk is not None and (
        instancia.version_id is None
        or instancia.version.estado != VersionOntologia.Estado.CANDIDATA
    ):
        if isinstance(instancia, Concepto):
            sinonimos = list(instancia.sinonimos.all())
        instancia = copy(instancia)
        instancia.pk = None
        instancia._state.adding = True

    for campo, valor in (cambios or {}).items():
        setattr(instancia, campo, valor)

    instancia.version = obtener_o_crear_version_candidata()
    if isinstance(instancia, Concepto):
        instancia.estado = Concepto.Estado.CANDIDATO
    instancia.save()
    for sinonimo in sinonimos:
        sinonimo.pk = None
        sinonimo._state.adding = True
        sinonimo.concepto = instancia
        sinonimo.save()
    return instancia


def guardar_concepto_borrador(concepto=None, **cambios):
    """Create or clone a concept into the open candidate version."""
    return guardar_borrador(concepto or Concepto(), cambios)


def guardar_relacion_borrador(relacion=None, **cambios):
    """Create or clone a relationship into the open candidate version."""
    return guardar_borrador(relacion or Relacion(), cambios)


def retirar_concepto(concepto):
    """Retire a concept while retaining its historical database row."""
    concepto.estado = Concepto.Estado.RETIRADO
    concepto.save(update_fields=("estado",))
    return concepto


def registrar_propuesta(
    *,
    termino,
    definicion_sugerida,
    evidencia,
    conceptos_cercanos="",
    umbral=0.2,
    buscador_equivalente=None,
):
    """Reuse an equivalent concept or register a genuinely new proposal."""

    if buscador_equivalente is None:
        from .services import concepto_equivalente

        buscador_equivalente = concepto_equivalente
    equivalente = buscador_equivalente(termino, umbral)
    if equivalente is not None:
        borrador = guardar_concepto_borrador(equivalente)
        sinonimo, _ = Sinonimo.objects.get_or_create(
            concepto=borrador, termino=termino
        )
        return sinonimo
    return Propuesta.objects.create(
        termino=termino,
        definicion_sugerida=definicion_sugerida,
        evidencia=evidencia,
        conceptos_cercanos=conceptos_cercanos,
    )


@transaction.atomic
def registrar_aparicion(propuesta, producto_id=None):
    """Register recurrence and promote at three appearances in two products."""
    propuesta = Propuesta.objects.select_for_update().get(pk=propuesta.pk)
    propuesta.contador_apariciones += 1

    if producto_id is not None:
        _, creada = AparicionPropuesta.objects.get_or_create(
            propuesta=propuesta, producto_id=producto_id
        )
        if creada:
            propuesta.productos_distintos += 1

    if (
        propuesta.estado == Propuesta.Estado.PENDIENTE
        and propuesta.contador_apariciones >= 3
        and propuesta.productos_distintos >= 2
    ):
        propuesta.estado = Propuesta.Estado.PRIORITARIA

    propuesta.save(
        update_fields=("contador_apariciones", "productos_distintos", "estado")
    )
    return propuesta


def evaluar_preguntas_competencia(version, respondedor):
    """Return competency questions whose injectable answer does not match."""
    fallidas = []
    for pregunta in PreguntaCompetencia.objects.order_by("pk"):
        if respondedor(pregunta, version) != pregunta.respuesta_esperada:
            fallidas.append(pregunta)
    return fallidas


def _tiene_cambios_sensibles(version):
    sensible = Q(tipo__iexact="diana") | Q(tipo__iexact="norma")
    if Concepto.objects.filter(version=version).filter(sensible).exists():
        return True

    relacion_sensible = (
        Q(concepto_origen__tipo__iexact="diana")
        | Q(concepto_origen__tipo__iexact="norma")
        | Q(concepto_destino__tipo__iexact="diana")
        | Q(concepto_destino__tipo__iexact="norma")
    )
    return Relacion.objects.filter(version=version).filter(relacion_sensible).exists()


def _validar_revisores(version, revisores):
    revisores = list(revisores)
    if not revisores:
        raise ErrorCertificacion("Se requiere al menos un revisor superusuario.")
    if any(
        getattr(revisor, "pk", None) is None
        or not getattr(revisor, "is_superuser", False)
        for revisor in revisores
    ):
        raise ErrorCertificacion("Todos los revisores deben ser superusuarios.")

    distintos = {revisor.pk: revisor for revisor in revisores}
    if _tiene_cambios_sensibles(version) and len(distintos) < 2:
        raise ErrorCertificacion(
            "Los cambios en dianas o normas requieren un segundo revisor distinto."
        )
    return list(distintos.values())


@transaction.atomic
def certificar_version(version, revisores, respondedor):
    """Activate a candidate only after its competency and review gates pass."""
    version = VersionOntologia.objects.select_for_update().get(pk=version.pk)
    if version.estado != VersionOntologia.Estado.CANDIDATA:
        raise ErrorCertificacion("Solo se puede certificar una versión candidata.")

    fallidas = evaluar_preguntas_competencia(version, respondedor)
    if fallidas:
        raise ErrorCertificacion(
            "La versión candidata no supera todas las preguntas de competencia."
        )
    revisores = _validar_revisores(version, revisores)

    VersionOntologia.objects.select_for_update().filter(
        estado=VersionOntologia.Estado.ACTIVA
    ).exclude(pk=version.pk).update(estado=VersionOntologia.Estado.RETIRADA)
    version.estado = VersionOntologia.Estado.ACTIVA
    version.save(update_fields=("estado",))
    version.conceptos.exclude(estado=Concepto.Estado.RETIRADO).update(
        estado=Concepto.Estado.ACTIVO
    )
    version.revisores.set(revisores)
    return version
