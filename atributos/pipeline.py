"""Candidate attribute orchestration from published composition to review."""

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import operator
import re
import unicodedata

from django.db import transaction

from composicion.models import ResultadoComposicion
from informes.models import Aseveracion, EjecucionAnalisis, RevisionInforme
from informes.ontology import capturar_version_ontologia
from ontologia.models import NormaAplicable
from productos.models import Version

from .models import AtributoCandidato, Declaracion, Hipotesis

Research = Callable[[str], str]


@dataclass
class _CandidateDraft:
    values: dict
    resultado: ResultadoComposicion | None = None
    normas: list[NormaAplicable] = field(default_factory=list)
    hipotesis: str = ""


_THRESHOLD = re.compile(
    r"^\s*(>=|<=|≥|≤|>|<|=)?\s*(\d+(?:[.,]\d+)?)\s*(.*?)\s*$"
)
_COMPARATORS = {
    ">=": operator.ge,
    "≥": operator.ge,
    "<=": operator.le,
    "≤": operator.le,
    ">": operator.gt,
    "<": operator.lt,
    "=": operator.eq,
    None: operator.ge,
}
_GENERIC_CONTENT_CONDITIONS = {
    "contenido",
    "declaracion de contenido",
    "declaraciones de contenido",
}


def _normalized(text):
    decomposed = unicodedata.normalize("NFKD", text.strip().casefold())
    return "".join(
        character
        for character in decomposed
        if not unicodedata.combining(character)
    )


def _compound_name(resultado):
    if resultado.compuesto is not None:
        return resultado.compuesto.nombre
    return resultado.compuesto_nombre or "compuesto sin identificar"


def _quantity_text(resultado):
    if resultado.cantidad_estimada is None:
        return "cantidad no disponible"
    amount = f"{resultado.cantidad_estimada.normalize():f}"
    return f"{amount} {resultado.unidad}".strip()


def _composition_support(resultado):
    return (
        f"Composición publicada: {_quantity_text(resultado)}; "
        f"procedencia {resultado.procedencia}, certeza {resultado.certeza}."
    )


def _condition_matches(norma, compound_name):
    condition = _normalized(norma.condicion)
    return (
        condition in _GENERIC_CONTENT_CONDITIONS
        or _normalized(compound_name) in condition
    )


def _threshold_matches(norma, resultado):
    if resultado.cantidad_estimada is None:
        return False
    if not norma.umbral.strip():
        return True
    match = _THRESHOLD.fullmatch(norma.umbral)
    if match is None:
        return False
    threshold_unit = match.group(3).strip()
    if threshold_unit and threshold_unit.casefold() != resultado.unidad.strip().casefold():
        return False
    try:
        threshold = Decimal(match.group(2).replace(",", "."))
    except InvalidOperation:
        return False
    comparator = _COMPARATORS[match.group(1)]
    return comparator(resultado.cantidad_estimada, threshold)


def _matching_norms(resultado, normas):
    name = _compound_name(resultado)
    return [
        norma
        for norma in normas
        if _condition_matches(norma, name)
        and _threshold_matches(norma, resultado)
    ]


def _mechanistic_hypothesis(compound_name, research):
    question = (
        "Formula una única pregunta mecanística abierta y acotada sobre el "
        f"compuesto de acervo {compound_name}. No uses nombres de empresas, "
        "productos, proveedores, proporciones ni secuencias privadas. "
        "Devuelve solo el enunciado de la pregunta."
    )
    if research is not None:
        response = research(question).strip()
        if response:
            return response
    return (
        f"¿Qué mecanismo molecular podría vincular {compound_name} con un "
        "atributo funcional del producto?"
    )


def _content_draft(resultado, normas):
    name = _compound_name(resultado)
    return _CandidateDraft(
        values={
            "nombre": f"Contenido de {name}",
            "interes_comercial": (
                f"Permitiría evaluar una comunicación de contenido de {name}."
            ),
            "plausibilidad": (
                "La composición publicada aporta una estimación; falta "
                "confirmación analítica del lote."
            ),
            "requisitos": (
                "Composición publicada y ensayo de laboratorio; revisión "
                "regulatoria si se formula una declaración."
            ),
            "soportes_presentes": _composition_support(resultado),
            "soportes_pendientes": (
                "Ensayo de laboratorio para confirmar el contenido en el lote."
            ),
            "costo_validacion": "Cotización de un ensayo bromatológico.",
            "via_evidencia": AtributoCandidato.ViaEvidencia.COMPOSICION,
        },
        resultado=resultado,
        normas=_matching_norms(resultado, normas),
    )


def _docking_draft(resultado, research):
    name = _compound_name(resultado)
    return _CandidateDraft(
        values={
            "nombre": f"Mecanismo potencial de {name}",
            "interes_comercial": (
                "Permitiría explorar un atributo funcional sin convertir la "
                "hipótesis en una afirmación comprobada."
            ),
            "plausibilidad": (
                "Existe un compuesto identificado en el acervo, pero el "
                "mecanismo y su relevancia funcional están abiertos."
            ),
            "requisitos": (
                "Diana y estructura verificadas, cribado molecular con "
                "control de redocking y revisión mecanística."
            ),
            "soportes_presentes": (
                f"Compuesto {name} identificado en el acervo; composición "
                "publicada disponible."
            ),
            "soportes_pendientes": (
                "Cribado molecular con controles verificados y evidencia "
                "mecanística revisada."
            ),
            "costo_validacion": (
                "Cómputo de cribado y revisión estructural; por estimar."
            ),
            "via_evidencia": AtributoCandidato.ViaEvidencia.CRIBADO,
        },
        hipotesis=_mechanistic_hypothesis(name, research),
    )


def _build_drafts(resultados, normas, research):
    drafts = []
    for resultado in resultados:
        drafts.append(_content_draft(resultado, normas))
        if resultado.compuesto is not None:
            drafts.append(_docking_draft(resultado, research))
    return drafts


def _store_declaration(ejecucion, candidato, resultado, norma):
    Declaracion.objects.create(
        empresa=ejecucion.empresa,
        candidato=candidato,
        texto=(
            f"Contenido de {_compound_name(resultado)}: "
            f"{_quantity_text(resultado)}."
        ),
        categoria="contenido",
        via_regulatoria=(
            f"{norma.norma}, {norma.articulo}: {norma.condicion} "
            f"(umbral: {norma.umbral or 'no especificado'})."
        ),
        soportes=_composition_support(resultado),
        pendientes=(
            "Revisión regulatoria de DatosCol y ensayo de laboratorio del lote."
        ),
        norma=norma,
    )


def _store_candidate(ejecucion, version, draft):
    candidato = AtributoCandidato.objects.create(
        empresa=ejecucion.empresa,
        version=version,
        ejecucion=ejecucion,
        **draft.values,
    )
    for norma in draft.normas:
        _store_declaration(ejecucion, candidato, draft.resultado, norma)
    if draft.hipotesis:
        Hipotesis.objects.create(
            empresa=ejecucion.empresa,
            version=version,
            enunciado=draft.hipotesis,
            estado=Hipotesis.Estado.ABIERTA,
            evidencia_cierre=(
                "Cribado molecular con controles verificados, revisión "
                "mecanística y ensayo funcional cuando corresponda."
            ),
        )
    Aseveracion.objects.create(
        empresa=ejecucion.empresa,
        ejecucion=ejecucion,
        texto=(
            f"Atributo candidato: {candidato.nombre}\n"
            f"Vía de evidencia: {candidato.via_evidencia}\n"
            f"Requisitos: {candidato.requisitos}\n"
            f"Soportes presentes: {candidato.soportes_presentes}\n"
            f"Soportes pendientes: {candidato.soportes_pendientes}"
        ),
        procedencia=Aseveracion.Procedencia.ESTIMADA,
        certeza=Aseveracion.Certeza.PLAUSIBLE,
    )


def generar_atributos(
    version: Version, *, research: Research | None = None
) -> RevisionInforme:
    """Generate evidence-specific candidates after composition publication."""
    composicion = (
        version.ejecuciones_analisis.filter(
            tipo=EjecucionAnalisis.Tipo.COMPOSICION,
            revisiones__estado=RevisionInforme.Estado.PUBLICADA,
        )
        .order_by("-pk")
        .first()
    )
    if composicion is None:
        raise ValueError(
            "Los atributos requieren una composición publicada para esta versión."
        )

    ejecucion = EjecucionAnalisis.objects.create(
        empresa=version.empresa,
        version=version,
        tipo=EjecucionAnalisis.Tipo.ATRIBUTOS,
        estado=EjecucionAnalisis.Estado.PENDIENTE,
    )
    ejecucion.transition_to(EjecucionAnalisis.Estado.EJECUTANDO)
    capturar_version_ontologia(ejecucion)
    step = "preparando candidatos e hipótesis"
    try:
        resultados = list(
            composicion.resultados_composicion.select_related("compuesto").order_by(
                "pk"
            )
        )
        normas = list(NormaAplicable.objects.order_by("pk"))
        drafts = _build_drafts(resultados, normas, research)
        step = "guardando atributos y creando la revisión"
        with transaction.atomic():
            for draft in drafts:
                _store_candidate(ejecucion, version, draft)
            ejecucion.transition_to(EjecucionAnalisis.Estado.COMPLETADA)
            revision = RevisionInforme.objects.create(
                empresa=ejecucion.empresa,
                ejecucion=ejecucion,
                estado=RevisionInforme.Estado.EN_COLA,
            )
        return revision
    except Exception as exc:
        # The atomic block can restore `ejecutando` while this instance says
        # `completada`; refresh before recording the failure.
        ejecucion.refresh_from_db(fields=["estado"])
        if ejecucion.estado == EjecucionAnalisis.Estado.EJECUTANDO:
            ejecucion.transition_to(EjecucionAnalisis.Estado.FALLIDA)
        ejecucion.detalle_fallo = f"{step}: {type(exc).__name__}: {exc}"
        ejecucion.save(update_fields=["detalle_fallo"])
        raise
