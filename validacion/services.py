"""Transactional laboratory actions that feed measured claims into review."""

from django.db import transaction

from informes.models import Aseveracion, EjecucionAnalisis, RevisionInforme
from productos.models import Version

from .models import Muestra, ResultadoAnalitico


def _claim_text(resultado, muestra):
    value = format(resultado.valor.normalize(), "f")
    text = f"{resultado.analito}: {value} {resultado.unidad}".strip()
    if resultado.metodo:
        text += f". Método: {resultado.metodo}"
    return f"{text}. Lote: {muestra.lote}."


@transaction.atomic
def registrar_resultado_medido(muestra, **data):
    """Store one measured result, its confirmed claim and a queued review."""
    muestra = (
        Muestra.objects.select_for_update()
        .select_related("laboratorio", "version")
        .get(pk=muestra.pk)
    )
    if muestra.estado not in {
        Muestra.Estado.INFORME_CARGADO,
        Muestra.Estado.VERIFICADO,
    }:
        raise ValueError(
            "Debe cargarse el informe del laboratorio antes de registrar resultados."
        )

    # Locking the version prevents two simultaneous samples from creating
    # separate executions for the same requested analysis type.
    version = Version.objects.select_for_update().get(pk=muestra.version_id)
    tipo = data["tipo_ejecucion"]
    if tipo not in {
        EjecucionAnalisis.Tipo.COMPOSICION,
        EjecucionAnalisis.Tipo.ATRIBUTOS,
    }:
        raise ValueError("El tipo de análisis debe ser composición o atributos.")

    ejecucion = (
        EjecucionAnalisis.objects.filter(
            empresa=muestra.empresa,
            version=version,
            tipo=tipo,
        )
        .order_by("pk")
        .first()
    )
    if ejecucion is None:
        ejecucion = EjecucionAnalisis.objects.create(
            empresa=muestra.empresa,
            version=version,
            tipo=tipo,
            estado=EjecucionAnalisis.Estado.COMPLETADA,
        )

    resultado = ResultadoAnalitico.objects.create(
        empresa=muestra.empresa,
        muestra=muestra,
        analito=data["analito"],
        valor=data["valor"],
        unidad=data["unidad"],
        metodo=data["metodo"],
    )
    aseveracion = Aseveracion.objects.create(
        empresa=muestra.empresa,
        ejecucion=ejecucion,
        texto=_claim_text(resultado, muestra),
        procedencia=Aseveracion.Procedencia.MEDIDA,
        certeza=Aseveracion.Certeza.CONFIRMADA,
        revision_bibliografica=Aseveracion.Revision.NO_APLICA,
    )
    RevisionInforme.objects.create(
        empresa=muestra.empresa,
        ejecucion=ejecucion,
        estado=RevisionInforme.Estado.EN_COLA,
    )
    if muestra.estado == Muestra.Estado.INFORME_CARGADO:
        muestra.transition_to(Muestra.Estado.VERIFICADO)
    return resultado, aseveracion
