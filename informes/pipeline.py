"""Diagnosis orchestration from a frozen formula to a queued report review."""

from collections.abc import Callable

from django.db import transaction

from investigacion import (
    CitationClaim,
    CitationVerification,
    CitationVerifier,
    EgressAction,
    EgressFilter,
    OutboundPayload,
    PrivateContext,
    RecipeItem,
    ResearchResult,
    resolver_pasaje,
    run_research,
)
from productos.models import Operacion, Version

from .models import Aseveracion, EjecucionAnalisis, RevisionInforme
from .reutilizacion import capturar_dependencias

Research = Callable[[str], ResearchResult]


def solicitar_diagnostico(
    version: Version, origen: str = "cliente"
) -> EjecucionAnalisis:
    """Freeze a version and atomically request one active diagnosis run."""
    with transaction.atomic():
        frozen_version = (
            Version.objects.select_for_update()
            .select_related("producto", "empresa")
            .get(pk=version.pk)
        )
        existing = (
            frozen_version.ejecuciones_analisis.filter(
                tipo=EjecucionAnalisis.Tipo.DIAGNOSTICO
            )
            .exclude(estado=EjecucionAnalisis.Estado.FALLIDA)
            .order_by("pk")
            .first()
        )
        if existing is not None:
            return existing

        if frozen_version.estado == Version.Estado.BORRADOR:
            frozen_version.estado = Version.Estado.CONGELADA
            frozen_version.save(update_fields=["estado"])
        elif frozen_version.estado != Version.Estado.CONGELADA:
            raise ValueError("Only a draft or frozen version can be diagnosed.")

        return EjecucionAnalisis.objects.create(
            empresa=frozen_version.empresa,
            version=frozen_version,
            tipo=EjecucionAnalisis.Tipo.DIAGNOSTICO,
            estado=EjecucionAnalisis.Estado.PENDIENTE,
            origen=origen,
        )


def _operation_text(operacion: Operacion) -> str:
    return " ".join(
        f"{operacion.tipo} {operacion.descripcion}".split()
    ).strip()


def _question(operacion: Operacion) -> str:
    operation = _operation_text(operacion) or "an unclassified processing operation"
    return (
        "What general scientific mechanisms and documented effects are relevant "
        f"to this processing operation: {operation}?"
    )


def _private_context(version: Version) -> PrivateContext:
    ingredientes = list(version.ingredientes.order_by("pk"))
    operaciones = list(version.operaciones.order_by("orden", "pk"))
    return PrivateContext(
        company_names=[version.empresa.nombre],
        product_names=[version.producto.nombre],
        supplier_names=[
            ingrediente.proveedor
            for ingrediente in ingredientes
            if ingrediente.proveedor
        ],
        recipe=[
            RecipeItem(
                ingredient=ingrediente.nombre,
                quantity=(
                    f"{ingrediente.cantidad} {ingrediente.unidad}".strip()
                    if ingrediente.cantidad is not None
                    else "quantity not recorded"
                ),
            )
            for ingrediente in ingredientes
        ],
        process=[_operation_text(operacion) for operacion in operaciones],
    )


def _pending_assertion(ejecucion, operacion, reason: str) -> Aseveracion:
    aseveracion = Aseveracion.objects.create(
        empresa=ejecucion.empresa,
        ejecucion=ejecucion,
        operacion=operacion,
        texto=f"Research was not sent: {reason}",
        procedencia=Aseveracion.Procedencia.BIBLIOGRAFICA,
        certeza=Aseveracion.Certeza.HIPOTESIS,
        verificacion=Aseveracion.Verificacion.PENDING,
    )
    capturar_dependencias(aseveracion)
    return aseveracion


def _citation_fields(verifications: list[CitationVerification]) -> dict:
    """Select one verified source when available, otherwise the first verdict."""
    if not verifications:
        return {"verificacion": Aseveracion.Verificacion.PENDING}

    selected = next(
        (
            verification
            for verification in verifications
            if verification.status == Aseveracion.Verificacion.VERIFIED
        ),
        verifications[0],
    )
    canonical = selected.canonical
    claim = selected.claim
    doi = (canonical.doi if canonical else None) or claim.doi or ""
    pmid = (canonical.pmid if canonical else None) or claim.pmid or ""
    title = (canonical.title if canonical else None) or claim.title or ""
    passage = (canonical.supporting_passage or "") if canonical else ""
    if canonical is not None and not passage and (doi or title):
        passage = resolver_pasaje(
            doi=doi or None,
            pmid=pmid or None,
            title=title or None,
        )
    return {
        "fuente_doi": doi,
        "fuente_pmid": pmid,
        "fuente_titulo": title,
        "fuente_url": canonical.source_url if canonical else "",
        "fuente_pasaje": passage,
        "verificacion": selected.status,
    }


def _store_claim(
    ejecucion: EjecucionAnalisis,
    operacion: Operacion,
    claim,
    verifier: CitationVerifier,
) -> Aseveracion:
    verifications = [
        verifier.verify(
            CitationClaim(
                title=citation.title,
                doi=citation.doi,
                pmid=citation.pmid,
            )
        )
        for citation in claim.citations
    ]
    citation_fields = _citation_fields(verifications)
    verified = (
        citation_fields["verificacion"] == Aseveracion.Verificacion.VERIFIED
    )
    aseveracion = Aseveracion.objects.create(
        empresa=ejecucion.empresa,
        ejecucion=ejecucion,
        operacion=operacion,
        texto=claim.text,
        procedencia=Aseveracion.Procedencia.BIBLIOGRAFICA,
        certeza=(
            Aseveracion.Certeza.PROBABLE
            if verified
            else Aseveracion.Certeza.HIPOTESIS
        ),
        **citation_fields,
    )
    capturar_dependencias(aseveracion)
    return aseveracion


def ejecutar_diagnostico(
    ejecucion: EjecucionAnalisis, *, research: Research | None = None
) -> RevisionInforme:
    """Research every operation, persist its claims, and queue DatosCol review."""
    research = research or run_research
    ejecucion.transition_to(EjecucionAnalisis.Estado.EJECUTANDO)
    ejecucion.intentos += 1
    ejecucion.save(update_fields=["intentos"])
    step = "preparing research"
    try:
        version = ejecucion.version
        egress = EgressFilter(_private_context(version))
        verifier = CitationVerifier()
        operaciones = version.operaciones.order_by("orden", "pk")
        completed_operation_ids = set(
            ejecucion.aseveraciones.filter(operacion__isnull=False).values_list(
                "operacion_id", flat=True
            )
        )
        for operacion in operaciones:
            if operacion.pk in completed_operation_ids:
                continue
            step = f"operation {operacion.pk} (order {operacion.orden})"
            decision = egress.evaluate(
                OutboundPayload(
                    task_id=str(ejecucion.pk),
                    question=_question(operacion),
                )
            )
            if decision.action not in (EgressAction.ALLOW, EgressAction.REDACT):
                _pending_assertion(ejecucion, operacion, decision.reason)
                continue

            result = research(decision.payload.question)
            for claim in result.claims:
                _store_claim(ejecucion, operacion, claim, verifier)

        step = "completing execution and queuing review"
        with transaction.atomic():
            ejecucion.transition_to(EjecucionAnalisis.Estado.COMPLETADA)
            revision, _created = RevisionInforme.objects.get_or_create(
                ejecucion=ejecucion,
                estado=RevisionInforme.Estado.EN_COLA,
                defaults={"empresa": ejecucion.empresa},
            )
        return revision
    except Exception as exc:
        # A failure in the final atomic block restores `ejecutando` in the
        # database, while this instance may still say `completada`.
        ejecucion.refresh_from_db(fields=["estado"])
        if ejecucion.estado == EjecucionAnalisis.Estado.EJECUTANDO:
            ejecucion.transition_to(EjecucionAnalisis.Estado.FALLIDA)
        ejecucion.detalle_fallo = f"{step}: {type(exc).__name__}: {exc}"
        ejecucion.save(update_fields=["detalle_fallo"])
        raise
