"""Dependency capture and conclusion reuse for derived product versions."""

from collections import deque
from collections.abc import Iterable
from decimal import Decimal

from django.db import transaction

from productos.models import Ingrediente, Operacion, Parametro, Version

from .models import (
    Aseveracion,
    DependenciaAseveracion,
    EjecucionAnalisis,
    ReutilizacionConclusion,
    RevisionInforme,
)


def _ingredient_snapshot(ingrediente: Ingrediente) -> str:
    if ingrediente.cantidad is None:
        return ""
    quantity = Decimal(str(ingrediente.cantidad)).normalize()
    return f"{format(quantity, 'f')} {ingrediente.unidad}".strip()


def capturar_dependencias(
    aseveracion: Aseveracion,
    *,
    ingredientes: Iterable[Ingrediente] = (),
) -> list[DependenciaAseveracion]:
    """Capture the linked operation, its parameters and explicit ingredients.

    The product schema does not link ingredients to operations. Callers that
    know an ingredient is relevant must pass it explicitly; unrelated formula
    additions therefore cannot invalidate an operation comparison.
    """
    operacion = aseveracion.operacion
    if operacion is None:
        return []

    dependencias = []
    dependencia, _ = DependenciaAseveracion.objects.update_or_create(
        empresa=aseveracion.empresa,
        aseveracion=aseveracion,
        tipo=DependenciaAseveracion.Tipo.OPERACION,
        elemento_id=operacion.pk,
        defaults={"valor_snapshot": operacion.tipo},
    )
    dependencias.append(dependencia)
    for parametro in operacion.parametros.order_by("pk"):
        dependencia, _ = DependenciaAseveracion.objects.update_or_create(
            empresa=aseveracion.empresa,
            aseveracion=aseveracion,
            tipo=DependenciaAseveracion.Tipo.PARAMETRO,
            elemento_id=parametro.pk,
            defaults={"valor_snapshot": parametro.valor or ""},
        )
        dependencias.append(dependencia)
    for ingrediente in sorted(ingredientes, key=lambda item: item.pk):
        dependencia, _ = DependenciaAseveracion.objects.update_or_create(
            empresa=aseveracion.empresa,
            aseveracion=aseveracion,
            tipo=DependenciaAseveracion.Tipo.INGREDIENTE,
            elemento_id=ingrediente.pk,
            defaults={"valor_snapshot": _ingredient_snapshot(ingrediente)},
        )
        dependencias.append(dependencia)
    return dependencias


def _one_or_problem(queryset, missing: str, ambiguous: str):
    records = list(queryset[:2])
    if not records:
        return None, missing
    if len(records) > 1:
        return None, ambiguous
    return records[0], None


def _evaluate_dependencies(
    aseveracion: Aseveracion,
    version_origen: Version,
    version_nueva: Version,
) -> tuple[str, str]:
    dependencias = list(aseveracion.dependencias.all())
    if not dependencias:
        return (
            ReutilizacionConclusion.Estado.REABIERTA,
            "no hay dependencias registradas para comprobar su aplicabilidad",
        )

    operacion_dependencias = [
        dependencia
        for dependencia in dependencias
        if dependencia.tipo == DependenciaAseveracion.Tipo.OPERACION
    ]
    if len(operacion_dependencias) != 1:
        return (
            ReutilizacionConclusion.Estado.REABIERTA,
            "la dependencia de operación es ambigua o no está registrada",
        )

    dependencia_operacion = operacion_dependencias[0]
    operacion_origen = Operacion.objects.filter(
        pk=dependencia_operacion.elemento_id,
        empresa_id=aseveracion.empresa_id,
        version=version_origen,
    ).first()
    if operacion_origen is None:
        return (
            ReutilizacionConclusion.Estado.REABIERTA,
            "no se puede recuperar la operación de origen",
        )

    operacion_nueva, problema = _one_or_problem(
        version_nueva.operaciones.filter(
            empresa_id=version_nueva.empresa_id,
            tipo=operacion_origen.tipo,
            orden=operacion_origen.orden,
        ),
        f"no se encontró la operación {operacion_origen.tipo} en la posición {operacion_origen.orden}",
        f"la operación {operacion_origen.tipo} en la posición {operacion_origen.orden} es ambigua",
    )
    if problema is not None:
        return ReutilizacionConclusion.Estado.REABIERTA, problema

    for dependencia in dependencias:
        if dependencia.tipo == DependenciaAseveracion.Tipo.PARAMETRO:
            parametro_origen = Parametro.objects.filter(
                pk=dependencia.elemento_id,
                empresa_id=aseveracion.empresa_id,
                operacion=operacion_origen,
            ).first()
            if parametro_origen is None:
                return (
                    ReutilizacionConclusion.Estado.REABIERTA,
                    "no se puede recuperar un parámetro de la operación de origen",
                )
            nombre = parametro_origen.nombre
            parametro_nuevo, problema = _one_or_problem(
                operacion_nueva.parametros.filter(
                    empresa_id=version_nueva.empresa_id,
                    nombre=parametro_origen.nombre,
                    unidad=parametro_origen.unidad,
                ),
                f"falta el parámetro {nombre} en la operación derivada",
                f"el parámetro {nombre} es ambiguo en la operación derivada",
            )
            if problema is not None:
                return ReutilizacionConclusion.Estado.REABIERTA, problema
            if parametro_nuevo.faltante or parametro_nuevo.valor is None:
                return (
                    ReutilizacionConclusion.Estado.REABIERTA,
                    f"falta el valor del parámetro {nombre}",
                )
            if parametro_nuevo.valor != dependencia.valor_snapshot:
                return (
                    ReutilizacionConclusion.Estado.REABIERTA,
                    f"el parámetro {nombre} cambió de "
                    f"{dependencia.valor_snapshot or 'sin valor'} a "
                    f"{parametro_nuevo.valor}",
                )

        elif dependencia.tipo == DependenciaAseveracion.Tipo.INGREDIENTE:
            ingrediente_origen = Ingrediente.objects.filter(
                pk=dependencia.elemento_id,
                empresa_id=aseveracion.empresa_id,
                version=version_origen,
            ).first()
            if ingrediente_origen is None:
                return (
                    ReutilizacionConclusion.Estado.REABIERTA,
                    "no se puede recuperar un ingrediente de la versión de origen",
                )
            nombre = ingrediente_origen.nombre
            ingrediente_nuevo, problema = _one_or_problem(
                version_nueva.ingredientes.filter(
                    empresa_id=version_nueva.empresa_id,
                    nombre=nombre,
                ),
                f"falta el ingrediente {nombre} en la versión derivada",
                f"el ingrediente {nombre} es ambiguo en la versión derivada",
            )
            if problema is not None:
                return ReutilizacionConclusion.Estado.REABIERTA, problema
            if ingrediente_nuevo.cantidad is None:
                return (
                    ReutilizacionConclusion.Estado.REABIERTA,
                    f"falta la cantidad del ingrediente {nombre}",
                )
            snapshot_nuevo = _ingredient_snapshot(ingrediente_nuevo)
            if snapshot_nuevo != dependencia.valor_snapshot:
                return (
                    ReutilizacionConclusion.Estado.REABIERTA,
                    f"el ingrediente {nombre} cambió de "
                    f"{dependencia.valor_snapshot or 'sin cantidad'} a "
                    f"{snapshot_nuevo}",
                )

    return (
        ReutilizacionConclusion.Estado.REUTILIZADA,
        "la operación y todas las dependencias registradas conservan sus valores",
    )


@transaction.atomic
def evaluar_reutilizacion(
    version_nueva: Version,
) -> list[ReutilizacionConclusion]:
    """Compare published source dependencies and record each reuse decision."""
    version_origen = version_nueva.version_origen
    if version_origen is None:
        raise ValueError(
            "La versión nueva debe tener una versión de origen para evaluar "
            "la reutilización."
        )

    revision_origen = (
        RevisionInforme.objects.filter(
            empresa_id=version_nueva.empresa_id,
            ejecucion__version=version_origen,
            ejecucion__tipo=EjecucionAnalisis.Tipo.DIAGNOSTICO,
            estado=RevisionInforme.Estado.PUBLICADA,
        )
        .select_related("ejecucion")
        .order_by("-fecha_decision", "-pk")
        .first()
    )
    # No sustituir un piloto publicado por un diagnóstico anterior.
    if revision_origen is None or hasattr(revision_origen.ejecucion, "piloto"):
        return []

    aseveraciones = list(
        revision_origen.ejecucion.aseveraciones.prefetch_related(
            "dependencias"
        ).order_by("pk")
    )
    evaluaciones = {}
    reabiertas = set()
    for aseveracion in aseveraciones:
        estado, detalle = _evaluate_dependencies(
            aseveracion, version_origen, version_nueva
        )
        if estado == ReutilizacionConclusion.Estado.REUTILIZADA:
            fundamento = (
                f"Se reutiliza la aseveración #{aseveracion.pk} de la revisión "
                f"#{revision_origen.pk}: {detalle}."
            )
        else:
            fundamento = (
                f"Se reabre la aseveración #{aseveracion.pk} de la revisión "
                f"#{revision_origen.pk}: {detalle}."
            )
            reabiertas.add(aseveracion.pk)
        evaluaciones[aseveracion.pk] = [estado, fundamento]

    # Reopening propagates through the support graph, including transitively.
    pendientes = deque(reabiertas)
    propagadas = set()
    ids_publicadas = set(evaluaciones)
    while pendientes:
        origen_id = pendientes.popleft()
        dependientes = Aseveracion.objects.filter(
            empresa_id=version_nueva.empresa_id,
            pk__in=ids_publicadas,
            apoyos__pk=origen_id,
        ).order_by("pk")
        for dependiente in dependientes:
            if dependiente.pk in propagadas:
                continue
            propagadas.add(dependiente.pk)
            evaluaciones[dependiente.pk] = [
                ReutilizacionConclusion.Estado.REABIERTA,
                f"Se reabre porque depende de la aseveración #{origen_id}, "
                "reabierta para esta versión derivada.",
            ]
            if dependiente.pk not in reabiertas:
                reabiertas.add(dependiente.pk)
                pendientes.append(dependiente.pk)

    decisiones = []
    for aseveracion in aseveraciones:
        estado, fundamento = evaluaciones[aseveracion.pk]
        decision, _ = ReutilizacionConclusion.objects.update_or_create(
            empresa=version_nueva.empresa,
            aseveracion_origen=aseveracion,
            version_nueva=version_nueva,
            defaults={"estado": estado, "fundamento": fundamento},
        )
        decisiones.append(decision)
    return decisiones
