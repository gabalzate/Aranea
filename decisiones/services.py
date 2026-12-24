"""Register investment decisions and their requested follow-up work."""

from django.db import transaction

from atributos.models import AtributoCandidato
from composicion.models import OpcionMejora
from cribado.models import SolicitudCribado
from productos.models import Version
from validacion.models import Muestra

from .models import Decision


def _validate_reference(reference, field_name, version):
    if reference is not None and (
        reference.version_id != version.pk
        or reference.empresa_id != version.empresa_id
    ):
        raise ValueError(
            f"La referencia {field_name} debe pertenecer a la misma "
            "versión y empresa que la decisión."
        )


def _screening_subject(version, opcion_mejora, atributo_candidato):
    """Choose an explicit subject or the first available version subject."""
    if atributo_candidato is None and opcion_mejora is None:
        atributo_candidato = version.atributos_candidatos.order_by("pk").first()
        if atributo_candidato is None:
            opcion_mejora = version.opciones_mejora.order_by("pk").first()
    if atributo_candidato is not None:
        return atributo_candidato.nombre, opcion_mejora, atributo_candidato
    return opcion_mejora.descripcion, opcion_mejora, atributo_candidato


def registrar_decision(
    version,
    tipo,
    regla_rango,
    *,
    opcion_mejora=None,
    atributo_candidato=None,
    laboratorio=None,
    resultado="",
):
    """Register a decision and create the requested screening or assay."""
    if tipo not in Decision.Tipo.values:
        raise ValueError("El tipo de decisión no es válido.")
    has_option = OpcionMejora.objects.filter(version=version).exists()
    has_candidate = AtributoCandidato.objects.filter(version=version).exists()
    if not has_option and not has_candidate:
        raise ValueError(
            "La decisión requiere al menos una opción de mejora o un "
            "atributo candidato para esta versión."
        )

    _validate_reference(opcion_mejora, "opcion_mejora", version)
    _validate_reference(atributo_candidato, "atributo_candidato", version)
    if (
        tipo == Decision.Tipo.CRIBADO
        and version.estado != Version.Estado.CONGELADA
    ):
        raise ValueError("La decisión de cribado requiere una versión congelada.")
    if tipo == Decision.Tipo.ENSAYO and laboratorio is None:
        # Muestra.laboratorio is non-null; never invent a laboratory provider.
        raise ValueError("La decisión de ensayo requiere un laboratorio.")

    with transaction.atomic():
        if tipo == Decision.Tipo.CRIBADO:
            candidato, opcion_mejora, atributo_candidato = _screening_subject(
                version, opcion_mejora, atributo_candidato
            )
        decision = Decision.objects.create(
            empresa=version.empresa,
            version=version,
            tipo=tipo,
            regla_rango=regla_rango,
            resultado=resultado,
            opcion_mejora=opcion_mejora,
            atributo_candidato=atributo_candidato,
        )
        if tipo == Decision.Tipo.CRIBADO:
            decision.solicitud_cribado = SolicitudCribado.objects.create(
                empresa=version.empresa,
                version=version,
                candidato=candidato,
                estado=SolicitudCribado.Estado.SOLICITADA,
            )
            decision.save(update_fields=["solicitud_cribado"])
        elif tipo == Decision.Tipo.ENSAYO:
            decision.muestra = Muestra.objects.create(
                empresa=version.empresa,
                version=version,
                lote=f"DEC-{decision.pk}",
                laboratorio=laboratorio,
                estado=Muestra.Estado.SOLICITADA,
            )
            decision.save(update_fields=["muestra"])
    return decision
