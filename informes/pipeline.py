"""Diagnosis orchestration from a frozen formula to a queued report review."""

from collections.abc import Callable

from django.conf import settings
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
from telemetria.consumo import ConsumoIntento
from telemetria.models import ResolucionElemento
from telemetria.seleccion import modelo_actual
from telemetria.services import registrar_resolucion_elemento

from .models import Aseveracion, EjecucionAnalisis, Piloto, RevisionInforme
from .ontology import capturar_version_ontologia
from .reutilizacion import capturar_dependencias

Research = Callable[[str], ResearchResult]
ResolutionClassifier = Callable[..., str]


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

        ejecucion = EjecucionAnalisis.objects.create(
            empresa=frozen_version.empresa,
            version=frozen_version,
            tipo=EjecucionAnalisis.Tipo.DIAGNOSTICO,
            estado=EjecucionAnalisis.Estado.PENDIENTE,
            origen=origen,
            modelo_investigacion=modelo_actual(),
        )
        permisos = getattr(settings, 'PILOTO_DIAGNOSTICOS', ())
        if isinstance(permisos, (tuple, list, set, frozenset)) and any(
            type(par) is tuple and par == (ejecucion.empresa_id, frozen_version.pk)
            and all(type(valor) is int for valor in par) for par in permisos
        ):
            if not (ejecucion.modelo_investigacion or '').strip():
                raise ValueError('Diagnóstico no apto para piloto.')
            Piloto.objects.create(empresa=frozen_version.empresa, version=frozen_version,
                                  ejecucion=ejecucion)
        return ejecucion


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


def _iniciar_diagnostico(ejecucion):
    ejecucion.transition_to(EjecucionAnalisis.Estado.EJECUTANDO)
    capturar_version_ontologia(ejecucion)
    ejecucion.intentos += 1
    ejecucion.save(update_fields=["intentos"])


def ejecutar_diagnostico(
    ejecucion: EjecucionAnalisis,
    *,
    research: Research | None = None,
    resolution_classifier: ResolutionClassifier | None = None,
    proveedores_piloto=None,
) -> RevisionInforme:
    """Research operations, persist claims, telemetry, and queue DatosCol review."""
    if Piloto.objects.filter(ejecucion_id=ejecucion.pk).exists():
        from .motor_piloto import ejecutar

        with transaction.atomic():
            esperado = (ejecucion.estado, ejecucion.intentos)
            ejecucion.refresh_from_db(from_queryset=EjecucionAnalisis.objects.select_for_update().filter(
                empresa_id=ejecucion.empresa_id, version_id=ejecucion.version_id,
                tipo=EjecucionAnalisis.Tipo.DIAGNOSTICO,
            ))
            if esperado != (ejecucion.estado, ejecucion.intentos):
                raise ValueError('Diagnóstico desactualizado.')
            _iniciar_diagnostico(ejecucion)
        return ejecutar(ejecucion, proveedores=proveedores_piloto, legado=research is not None)

    if proveedores_piloto is not None:
        raise ValueError('Diagnóstico sin marca de piloto.')
    resolution_classifier = resolution_classifier or _default_resolution_classifier
    _iniciar_diagnostico(ejecucion)
    consumo = ConsumoIntento(ejecucion)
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

            result = consumo.call(decision.payload.question, run_research, research)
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
        consumo.record()
