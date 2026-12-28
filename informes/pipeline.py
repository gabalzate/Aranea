"""Diagnosis orchestration from a frozen formula to a queued report review."""

from collections.abc import Callable
from decimal import Decimal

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
from telemetria.models import ResolucionElemento
from telemetria.services import (
    registrar_costo_intento,
    registrar_resolucion_elemento,
)

from .models import Aseveracion, EjecucionAnalisis, RevisionInforme
from .ontology import capturar_version_ontologia
from .reutilizacion import capturar_dependencias

Research = Callable[[str], ResearchResult]
ResolutionClassifier = Callable[..., str]

# Documented provisional estimate: COP 10,000 / 1M input tokens and COP
# 30,000 / 1M output tokens. It is replaced by provider billing reconciliation.
COP_POR_TOKEN_ENTRADA = Decimal("0.01")
COP_POR_TOKEN_SALIDA = Decimal("0.03")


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


def _research_claims(result):
    """Accept either run_research output or ResearchRunner's public result."""
    synthesis = getattr(result, "synthesis", result)
    return synthesis.claims


def _result_token_usages(result):
    """Extract checkpoint token counts without depending on runner internals."""
    checkpoints = getattr(result, "checkpoints", None)
    if checkpoints is not None:
        return [
            checkpoint.token_usage
            for checkpoint in checkpoints
            if checkpoint.token_usage
        ]
    usage = getattr(result, "token_usage", None)
    return [usage] if usage else []


def _estimated_api_cost(usages):
    """Aggregate known tokens; total-only usage uses the input-token rate."""
    if not usages:
        return None
    input_tokens = 0
    output_tokens = 0
    total_only_tokens = 0
    for usage in usages:
        input_tokens += usage.get("input_tokens", 0)
        output_tokens += usage.get("output_tokens", 0)
        if not usage.get("input_tokens") and not usage.get("output_tokens"):
            total_only_tokens += usage.get("total_tokens", 0)
    cost = (
        Decimal(input_tokens + total_only_tokens) * COP_POR_TOKEN_ENTRADA
        + Decimal(output_tokens) * COP_POR_TOKEN_SALIDA
    )
    return cost.quantize(Decimal("0.01"))


def _default_resolution_classifier(*, research_used, resolved, **_context):
    """Classify the pipeline's explicit source path.

    Claims supplied before processing represent approved acervo knowledge and
    need no research. Claims produced by this research run are wholly new; no
    stored claims leave the element pending. A classifier injected by an acervo
    integration can return ``mixto`` (or override another outcome) using the
    request timestamp supplied in its context.
    """
    if not resolved:
        return ResolucionElemento.Resultado.PENDIENTE
    if research_used:
        return ResolucionElemento.Resultado.NUEVO
    return ResolucionElemento.Resultado.ACERVO


def _record_operation_resolution(
    ejecucion,
    operacion,
    classifier,
    *,
    research_used,
    resolved,
):
    resultado = classifier(
        ejecucion=ejecucion,
        operacion=operacion,
        fecha_solicitud=ejecucion.fecha,
        research_used=research_used,
        resolved=resolved,
    )
    return registrar_resolucion_elemento(
        ejecucion,
        tipo=ResolucionElemento.Tipo.OPERACION,
        elemento_id=operacion.pk,
        resultado=resultado,
    )


def ejecutar_diagnostico(
    ejecucion: EjecucionAnalisis,
    *,
    research: Research | None = None,
    resolution_classifier: ResolutionClassifier | None = None,
) -> RevisionInforme:
    """Research operations, persist claims, telemetry, and queue DatosCol review."""
    research = research or run_research
    resolution_classifier = resolution_classifier or _default_resolution_classifier
    ejecucion.transition_to(EjecucionAnalisis.Estado.EJECUTANDO)
    capturar_version_ontologia(ejecucion)
    ejecucion.intentos += 1
    ejecucion.save(update_fields=["intentos"])
    attempt_number = ejecucion.intentos
    token_usages = []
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
                if not ejecucion.resoluciones.filter(
                    tipo=ResolucionElemento.Tipo.OPERACION,
                    elemento_id=operacion.pk,
                ).exists():
                    _record_operation_resolution(
                        ejecucion,
                        operacion,
                        resolution_classifier,
                        research_used=False,
                        resolved=True,
                    )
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
                _record_operation_resolution(
                    ejecucion,
                    operacion,
                    resolution_classifier,
                    research_used=False,
                    resolved=False,
                )
                continue

            result = research(decision.payload.question)
            token_usages.extend(_result_token_usages(result))
            claims = _research_claims(result)
            for claim in claims:
                _store_claim(ejecucion, operacion, claim, verifier)
            _record_operation_resolution(
                ejecucion,
                operacion,
                resolution_classifier,
                research_used=True,
                resolved=bool(claims),
            )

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
    finally:
        estimated_cost = _estimated_api_cost(token_usages)
        registrar_costo_intento(
            ejecucion,
            intento=attempt_number,
            costo_api=estimated_cost,
            costo_compute=(Decimal("0.00") if estimated_cost is not None else None),
            origen=ejecucion.origen,
            estimado=estimated_cost is not None,
        )
