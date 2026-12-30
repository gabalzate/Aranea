"""Composition orchestration from ingredient quantities to queued review."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
import re

from django.db import transaction

from informes.models import Aseveracion, EjecucionAnalisis, RevisionInforme
from informes.ontology import capturar_version_ontologia
from investigacion import run_research
from ontologia.models import Compuesto
from productos.models import Operacion, Version
from telemetria.consumo import ConsumoIntento
from telemetria.seleccion import modelo_actual

from .models import ContenidoCompuesto, OpcionMejora, ResultadoComposicion

Research = Callable[[str], str]

_CERTAINTY_ORDER = {
    Aseveracion.Certeza.CONFIRMADA: 0,
    Aseveracion.Certeza.PROBABLE: 1,
    Aseveracion.Certeza.PLAUSIBLE: 2,
    Aseveracion.Certeza.HIPOTESIS: 3,
    Aseveracion.Certeza.DESCARTADA: 4,
}


@dataclass
class _InventoryItem:
    compuesto: Compuesto | None
    compuesto_nombre: str
    cantidad: Decimal
    unidad: str
    procedencia: str = ResultadoComposicion.Procedencia.CALCULADA
    certeza: str = Aseveracion.Certeza.CONFIRMADA
    estimated_input: bool = False
    supuestos: list[str] = field(default_factory=list)

    @property
    def nombre(self):
        return self.compuesto.nombre if self.compuesto else self.compuesto_nombre


def _least_certain(*certezas):
    return max(certezas, key=_CERTAINTY_ORDER.__getitem__)


def _initial_inventory(ingredientes):
    inventory = []
    for ingrediente in ingredientes:
        compuesto = (
            Compuesto.objects.filter(nombre__iexact=ingrediente.nombre)
            .order_by("pk")
            .first()
        )
        inventory.append(
            _InventoryItem(
                compuesto=compuesto,
                compuesto_nombre="" if compuesto else ingrediente.nombre,
                cantidad=ingrediente.cantidad,
                unidad=ingrediente.unidad,
            )
        )
    return inventory


def _compound_inventory(ingredientes):
    """Decompose declared ingredient contents without changing ingredient items."""
    contenidos = (
        ContenidoCompuesto.objects.filter(ingrediente__in=ingredientes)
        .select_related("ingrediente", "compuesto")
        .order_by("ingrediente_id", "pk")
    )
    inventory = []
    for contenido in contenidos:
        ingrediente = contenido.ingrediente
        cantidad = ingrediente.cantidad * contenido.fraccion
        estimado = (
            contenido.procedencia == ContenidoCompuesto.Procedencia.ESTIMADA
        )
        supuestos = [
            f"Contenido de {contenido.compuesto.nombre} en "
            f"{ingrediente.nombre}: {ingrediente.cantidad} "
            f"{ingrediente.unidad} × fracción {contenido.fraccion} = "
            f"{cantidad} {ingrediente.unidad}; procedencia de la fracción: "
            f"{contenido.procedencia}."
        ]
        if contenido.supuestos.strip():
            supuestos.append(contenido.supuestos.strip())
        if estimado:
            supuestos.append(
                "ESTIMACIÓN: la fracción de contenido no es un valor medido; "
                "pendiente de validación."
            )
        inventory.append(
            _InventoryItem(
                compuesto=contenido.compuesto,
                compuesto_nombre="",
                cantidad=cantidad,
                unidad=ingrediente.unidad,
                procedencia=ResultadoComposicion.Procedencia.ESTIMADA,
                certeza=(
                    Aseveracion.Certeza.PROBABLE
                    if estimado
                    else Aseveracion.Certeza.CONFIRMADA
                ),
                estimated_input=estimado,
                supuestos=supuestos,
            )
        )
    return inventory


def _matching_rule(item, operacion):
    operation_type = operacion.tipo.strip().casefold()
    if item.compuesto is None or not operation_type:
        return None
    rules = item.compuesto.transformaciones_como_origen.order_by("pk")
    return next(
        (
            rule
            for rule in rules
            if operation_type in rule.condiciones.strip().casefold()
        ),
        None,
    )


def _research_assumption(item, operacion, research):
    operation = operacion.tipo.strip() or "operación sin clasificar"
    if research is not None:
        assumption = research(
            "¿Qué supuesto general de retención puede aplicarse a "
            f"{item.nombre} durante {operation}?"
        ).strip()
        if assumption:
            return f"{operation}: {assumption}"
    return (
        f"{operation}: no hay una transformación con factor de retención "
        f"conocido para {item.nombre}; se conserva la cantidad como estimación."
    )


def _apply_operation(item, operacion, research):
    rule = _matching_rule(item, operacion)
    if rule is not None and rule.factor_retencion is not None:
        item.cantidad *= rule.factor_retencion
        item.compuesto = rule.compuesto_destino or rule.compuesto_origen
        item.compuesto_nombre = "" if item.compuesto else item.compuesto_nombre
        item.procedencia = ResultadoComposicion.Procedencia.CALCULADA
        if item.estimated_input or operacion.datos_aproximados:
            item.certeza = _least_certain(
                item.certeza, Aseveracion.Certeza.PROBABLE
            )
        return item

    item.supuestos.append(_research_assumption(item, operacion, research))
    item.procedencia = ResultadoComposicion.Procedencia.ESTIMADA
    item.estimated_input = True
    item.certeza = _least_certain(item.certeza, Aseveracion.Certeza.PROBABLE)
    return item


def _apply_compound_operation(item, operacion, research):
    """Reuse operation matching while making retention-factor provenance explicit."""
    rule = _matching_rule(item, operacion)
    item = _apply_operation(item, operacion, research)
    if rule is not None and rule.factor_retencion is not None:
        item.supuestos.append(
            f"{operacion.tipo}: se aplicó "
            f"factor_retencion={rule.factor_retencion} a "
            f"{rule.compuesto_origen.nombre}. ESTIMACIÓN: el factor de "
            "retención es provisional, no un valor medido; pendiente de "
            "validación experimental."
        )
        item.certeza = _least_certain(
            item.certeza, Aseveracion.Certeza.PROBABLE
        )
    return item


def _store_result(ejecucion, version, item):
    supuestos = "\n".join(dict.fromkeys(item.supuestos))
    resultado = ResultadoComposicion.objects.create(
        empresa=ejecucion.empresa,
        ejecucion=ejecucion,
        version=version,
        compuesto=item.compuesto,
        compuesto_nombre=item.compuesto_nombre,
        cantidad_estimada=item.cantidad,
        unidad=item.unidad,
        procedencia=item.procedencia,
        certeza=item.certeza,
        supuestos=supuestos,
    )
    texto = (
        f"Composición de {resultado}: procedencia {item.procedencia}, "
        f"certeza {item.certeza}."
    )
    if supuestos:
        texto = f"{texto} Supuestos: {supuestos}"
    Aseveracion.objects.create(
        empresa=ejecucion.empresa,
        ejecucion=ejecucion,
        texto=texto,
        procedencia=item.procedencia,
        certeza=item.certeza,
    )


def calcular_composicion(
    version: Version, *, research: Research | None = None
) -> RevisionInforme:
    """Calculate a version's finished composition and queue its review."""
    ingredientes = [
        ingrediente
        for ingrediente in version.ingredientes.order_by("pk")
        if ingrediente.cantidad is not None
    ]
    if not ingredientes:
        raise ValueError(
            "La composición requiere al menos un ingrediente con cantidad."
        )

    ejecucion = EjecucionAnalisis.objects.create(
        empresa=version.empresa,
        version=version,
        tipo=EjecucionAnalisis.Tipo.COMPOSICION,
        estado=EjecucionAnalisis.Estado.PENDIENTE,
    )
    ejecucion.transition_to(EjecucionAnalisis.Estado.EJECUTANDO)
    capturar_version_ontologia(ejecucion)
    step = "preparando el inventario"
    try:
        inventory = _initial_inventory(ingredientes)
        compound_inventory = _compound_inventory(ingredientes)
        for operacion in version.operaciones.order_by("orden", "pk"):
            step = f"operación {operacion.pk} ({operacion.tipo or 'sin clasificar'})"
            inventory = [
                _apply_operation(item, operacion, research) for item in inventory
            ]
            compound_inventory = [
                _apply_compound_operation(item, operacion, research)
                for item in compound_inventory
            ]

        step = "guardando resultados y creando la revisión"
        with transaction.atomic():
            for item in [*inventory, *compound_inventory]:
                _store_result(ejecucion, version, item)
            ejecucion.transition_to(EjecucionAnalisis.Estado.COMPLETADA)
            revision = RevisionInforme.objects.create(
                empresa=ejecucion.empresa,
                ejecucion=ejecucion,
                estado=RevisionInforme.Estado.EN_COLA,
            )
        return revision
    except Exception as exc:
        # The final atomic block may restore `ejecutando` in the database
        # while this instance still says `completada`.
        ejecucion.refresh_from_db(fields=["estado"])
        if ejecucion.estado == EjecucionAnalisis.Estado.EJECUTANDO:
            ejecucion.transition_to(EjecucionAnalisis.Estado.FALLIDA)
        ejecucion.detalle_fallo = f"{step}: {type(exc).__name__}: {exc}"
        ejecucion.save(update_fields=["detalle_fallo"])
        raise


ImprovementResearch = Callable[[str], Iterable[Mapping[str, object]]]

_IMPROVEMENT_QUESTION = (
    "Propón mejoras generales de proceso o formulación sin usar nombres de "
    "empresas, productos, proveedores, proporciones ni secuencias privadas. "
    "Devuelve cada opción como una aseveración con estas cuatro líneas: "
    "descripcion, beneficio_esperado, riesgo y como_comprobaria, cada una "
    "seguida de dos puntos y su texto."
)
_OPTION_FIELDS = (
    "descripcion",
    "beneficio_esperado",
    "riesgo",
    "como_comprobaria",
)
_OPTION_LABEL = re.compile(
    r"^\s*(?:[-*]\s*)?(" + "|".join(_OPTION_FIELDS) + r")\s*:\s*",
    re.IGNORECASE | re.MULTILINE,
)


def _research_improvements(result):
    """Adapt the general research result to the four-field option contract."""
    options = []
    for claim in result.claims:
        labels = list(_OPTION_LABEL.finditer(claim.text))
        option = {}
        for index, label in enumerate(labels):
            end = labels[index + 1].start() if index + 1 < len(labels) else None
            option[label.group(1).lower()] = claim.text[label.end() : end].strip()
        options.append(option)
    return options


def _rank_improvements(options):
    """Rank options with a transparent, deterministic specificity baseline.

    Benefit and verification add their word count, while risk subtracts its
    word count. Each criterion is capped at ten words and divided by ten, so
    relevancia = benefit_detail + verification_detail - risk_detail. The cap
    prevents verbosity from dominating; plant data never enters the question
    or leaves the server. This baseline is a ranking heuristic, not a measure
    of scientific effect size.
    """
    ranked = []
    for raw_option in options:
        option = {}
        for field_name in _OPTION_FIELDS:
            value = raw_option.get(field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    "Cada opción de mejora requiere descripción, beneficio "
                    "esperado, riesgo y cómo se comprobaría."
                )
            option[field_name] = value.strip()
        scores = {
            field_name: Decimal(min(len(option[field_name].split()), 10)) / 10
            for field_name in _OPTION_FIELDS
        }
        option["relevancia"] = (
            scores["beneficio_esperado"]
            + scores["como_comprobaria"]
            - scores["riesgo"]
        )
        ranked.append(option)
    return sorted(ranked, key=lambda option: option["relevancia"], reverse=True)


def _store_improvement(ejecucion, version, option):
    opcion = OpcionMejora.objects.create(
        empresa=ejecucion.empresa,
        version=version,
        ejecucion=ejecucion,
        **option,
    )
    Aseveracion.objects.create(
        empresa=ejecucion.empresa,
        ejecucion=ejecucion,
        texto=(
            f"Opción de mejora: {opcion.descripcion}\n"
            f"Beneficio esperado: {opcion.beneficio_esperado}\n"
            f"Riesgo: {opcion.riesgo}\n"
            f"Cómo se comprobaría: {opcion.como_comprobaria}\n"
            f"Relevancia: {opcion.relevancia}"
        ),
        procedencia=Aseveracion.Procedencia.ESTIMADA,
        certeza=Aseveracion.Certeza.PLAUSIBLE,
    )


def generar_mejoras(
    version: Version, *, research: ImprovementResearch | None = None,
    modelo: str | None = None,
) -> RevisionInforme:
    """Generate ranked improvements after publication of the version's diagnosis."""
    diagnostico_publicado = version.ejecuciones_analisis.filter(
        tipo=EjecucionAnalisis.Tipo.DIAGNOSTICO,
        revisiones__estado=RevisionInforme.Estado.PUBLICADA,
    ).exists()
    if not diagnostico_publicado:
        raise ValueError(
            "Las mejoras requieren un diagnóstico publicado para esta versión."
        )

    ejecucion = EjecucionAnalisis.objects.create(
        empresa=version.empresa,
        version=version,
        tipo=EjecucionAnalisis.Tipo.MEJORAS,
        modelo_investigacion=modelo if modelo is not None else modelo_actual(),
        intentos=1,
        estado=EjecucionAnalisis.Estado.PENDIENTE,
    )
    ejecucion.transition_to(EjecucionAnalisis.Estado.EJECUTANDO)
    capturar_version_ontologia(ejecucion)
    consumo = ConsumoIntento(ejecucion)
    step = "obteniendo opciones de mejora"
    try:
        result = consumo.call(_IMPROVEMENT_QUESTION, run_research, research)
        options = _rank_improvements(
            _research_improvements(result) if research is None else result
        )
        step = "guardando opciones y creando la revisión"
        with transaction.atomic():
            for option in options:
                _store_improvement(ejecucion, version, option)
            ejecucion.transition_to(EjecucionAnalisis.Estado.COMPLETADA)
            revision = RevisionInforme.objects.create(
                empresa=ejecucion.empresa,
                ejecucion=ejecucion,
                estado=RevisionInforme.Estado.EN_COLA,
            )
        return revision
    except Exception as exc:
        ejecucion.refresh_from_db(fields=["estado"])
        if ejecucion.estado == EjecucionAnalisis.Estado.EJECUTANDO:
            ejecucion.transition_to(EjecucionAnalisis.Estado.FALLIDA)
        ejecucion.detalle_fallo = f"{step}: {type(exc).__name__}: {exc}"
        ejecucion.save(update_fields=["detalle_fallo"])
        raise
    finally:
        consumo.record()
