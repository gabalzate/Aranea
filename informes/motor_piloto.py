"""Motor interno; solo pipeline inicia intentos persistentes."""

from dataclasses import dataclass, replace

from django.db import transaction

from investigacion.config import get_settings
from investigacion.research import build_nan_model
from investigacion.runner import ResearchRunner

from pydantic_ai.usage import RunUsage

from .auditor import Auditoria, auditar
from .investigador import investigar
from .medicion_piloto import MedidorPiloto
from .models import RevisionInforme
from .pipeline import _default_resolution_classifier, _record_operation_resolution
from .privacidad import PilotBlocked, PilotScope, _closed
from .registro_piloto import _ficha, registrar_operacion


@dataclass(frozen=True, repr=False)
class ResultadoSombra:
    auditoria: Auditoria
    fichas: tuple[dict, ...]
    uso_investigador: RunUsage


def _proveedores(nombre):
    configuracion = replace(get_settings(), nan_model=nombre)
    modelo = build_nan_model(configuracion)
    return modelo, ResearchRunner(settings=configuracion, model=modelo).clients


def _pendientes(run, cerradas):
    for op in run.version.operaciones.order_by('orden', 'pk'):
        if op.pk not in cerradas:
            scope = PilotScope(empresa_id=run.empresa_id, version_id=run.version_id,
                               ejecucion_id=run.pk, operacion_id=op.pk)
            scope.topics()
            yield op, scope


@transaction.atomic
def _cerrar(run, op, auditoria):
    cierre = registrar_operacion(auditoria, empresa_id=run.empresa_id)
    _record_operation_resolution(run, op, _default_resolution_classifier,
                                 research_used=True, resolved=bool(cierre.atomos))


def _etapas(run, medicion, proveedores, *, persistir):
    cerradas = set()
    if persistir:
        cerradas.update(run.piloto.operaciones.values_list('operacion_id', flat=True))
    pendientes = list(_pendientes(run, cerradas))
    resultados = []
    if pendientes:
        modelo, clientes = proveedores(run.modelo_investigacion)
    for op, scope in pendientes:
        with medicion.etapa(op, 'investigador') as usage:
            lote = investigar(scope, clients=clientes, model=modelo, usage=usage)
        with medicion.etapa(op, 'auditor') as usage:
            auditoria = auditar(lote, model=modelo, usage=usage)
        with medicion.etapa(op, 'redactor'):
            if persistir:
                _cerrar(run, op, auditoria)
            else:
                fichas = tuple(_ficha(a) for a in auditoria.atomos)
                resultados.append(ResultadoSombra(auditoria, fichas, lote.usage))
    return tuple(resultados)


@_closed
def sombra(ejecucion, *, proveedores):
    """Sin proveedores por defecto, persistencia de resultados ni transición."""
    medicion = MedidorPiloto(ejecucion, sombra=True)
    resultados = _etapas(ejecucion, medicion, proveedores, persistir=False)
    return resultados, medicion.detalles


@_closed
def ejecutar(run, *, proveedores, legado):
    try:
        medicion = MedidorPiloto(run)
        try:
            if legado or run.revisiones.exists():
                raise PilotBlocked
            fabrica = _proveedores if proveedores is None else proveedores
            _etapas(run, medicion, fabrica, persistir=True)
        finally:
            medicion.registrar()
        with transaction.atomic():
            run.detalle_fallo = ''
            run.save(update_fields=['detalle_fallo'])
            run.transition_to(run.Estado.COMPLETADA)
            return RevisionInforme.objects.create(empresa_id=run.empresa_id, ejecucion=run,
                                                  estado=RevisionInforme.Estado.EN_COLA)
    except Exception:
        with transaction.atomic():
            run.refresh_from_db(from_queryset=type(run).objects.select_for_update())
            if run.estado == run.Estado.EJECUTANDO:
                run.detalle_fallo = 'Investigación no disponible.'
                run.save(update_fields=['detalle_fallo'])
                run.transition_to(run.Estado.FALLIDA)
        raise
