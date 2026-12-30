"""Medición interna: el servicio autorizado aporta ejecución, operación y modelo fijado."""

from contextlib import contextmanager
from dataclasses import asdict, dataclass
from decimal import Decimal
from time import monotonic_ns

from django.core.exceptions import ValidationError
from django.db import transaction
from pydantic_ai.usage import RunUsage

from productos.models import Operacion, Version
from telemetria.consumo import COP_POR_TOKEN_ENTRADA, COP_POR_TOKEN_SALIDA, _count
from telemetria.services import registrar_costo_intento

from .models import EjecucionAnalisis, MedicionPiloto, _MEDICION


def _exigir(condicion):
    if not condicion:
        raise ValidationError('Medición de piloto no válida.')


def leer_mediciones(ejecucion, *, empresa_id):
    """Todos los intentos; empresa_id procede de la autorización, no del formulario."""
    _exigir(type(empresa_id) is int and empresa_id == ejecucion.empresa_id)
    return tuple(MedicionPiloto.objects.filter(
        empresa_id=empresa_id, piloto__empresa_id=empresa_id, piloto__ejecucion_id=ejecucion.pk,
        piloto__ejecucion__empresa_id=empresa_id, piloto__ejecucion__version_id=ejecucion.version_id,
        piloto__version_id=ejecucion.version_id, piloto__version__empresa_id=empresa_id,
        piloto__version__producto__empresa_id=empresa_id,
        operacion__empresa_id=empresa_id, operacion__version_id=ejecucion.version_id,
    ).order_by('intento', 'pk'))


@dataclass(frozen=True)
class Detalle:
    operacion_id: int
    etapa: str
    tokens_entrada: int | None
    tokens_salida: int | None
    tokens_totales: int | None
    costo_cop: Decimal | None
    duracion_ms: int
    parcial: bool
    fallo: bool


def _detalle(pk, etapa, usage, ms, fallo):
    entrada = salida = 0
    if etapa != 'redactor':
        # RunUsage inicia ambos contadores a cero incluso sin informe del proveedor.
        datos = dict(input_tokens=usage.input_tokens, output_tokens=usage.output_tokens)
        entrada, salida = _count(datos, 'input_tokens'), _count(datos, 'output_tokens')
        if not entrada and not salida:
            entrada = salida = None
    incompleto = entrada is None or salida is None
    total = None if incompleto else entrada + salida
    costo = None
    if entrada is not None or salida is not None:
        costo = (entrada or 0) * COP_POR_TOKEN_ENTRADA + (salida or 0) * COP_POR_TOKEN_SALIDA
    return Detalle(pk, etapa, entrada, salida, total, costo, ms, fallo or incompleto, fallo)


class MedidorPiloto:
    def __init__(self, ejecucion, *, sombra=False):
        self._ambito = dict(pk=ejecucion.pk, empresa_id=ejecucion.empresa_id,
                            version_id=ejecucion.version_id, intentos=ejecucion.intentos,
                            modelo_investigacion=ejecucion.modelo_investigacion)
        _exigir(type(ejecucion.intentos) is int and ejecucion.intentos > 0
                and (ejecucion.modelo_investigacion or '').strip()
                and ejecucion.estado == EjecucionAnalisis.Estado.EJECUTANDO)
        self._sombra = sombra
        self._filas = {}
        self._activo = self._cerrado = False
        self._validar()

    def _validar(self, bloquear=False):
        empresa = self._ambito['empresa_id']
        runs = EjecucionAnalisis.objects.filter(
            **self._ambito, tipo=EjecucionAnalisis.Tipo.DIAGNOSTICO,
            estado=EjecucionAnalisis.Estado.EJECUTANDO, version__estado=Version.Estado.CONGELADA,
            version__empresa_id=empresa, version__producto__empresa_id=empresa)
        if not self._sombra:
            runs = runs.filter(piloto__empresa_id=empresa, piloto__version_id=self._ambito['version_id'])
        run = (runs.select_for_update() if bloquear else runs).first()
        _exigir(run and (self._sombra or not run.costos_intentos.filter(intento=run.intentos).exists()))
        return run

    def _operaciones(self):
        return Operacion.objects.filter(empresa_id=self._ambito['empresa_id'], version_id=self._ambito['version_id'])

    @property
    def detalles(self):
        return tuple(self._filas.values())

    @contextmanager
    def etapa(self, operacion, etapa):
        _exigir(not self._activo and not self._cerrado and isinstance(operacion, Operacion)
                and type(etapa) is str and etapa in ('investigador', 'auditor', 'redactor'))
        self._validar()
        clave = operacion.pk, etapa
        _exigir(clave not in self._filas and self._operaciones().filter(
            pk=operacion.pk, empresa_id=operacion.empresa_id, version_id=operacion.version_id).exists())
        usage = RunUsage()
        self._activo = fallo = True
        inicio = monotonic_ns()
        try:
            yield usage
            fallo = False
        finally:
            ms = (monotonic_ns() - inicio) // 1_000_000
            self._activo = False
            self._filas[clave] = _detalle(*clave, usage, ms, fallo)

    @transaction.atomic
    def registrar(self):
        _exigir(not self._sombra and not self._activo and not self._cerrado)
        run = self._validar(bloquear=True)
        piloto = run.piloto
        ids = {d.operacion_id for d in self.detalles}
        ops = self._operaciones().select_for_update().in_bulk(ids)
        _exigir(ids == ops.keys() and not piloto.mediciones.filter(intento=run.intentos).exists())
        for d in self.detalles:
            fila = MedicionPiloto(empresa_id=run.empresa_id, piloto=piloto, intento=run.intentos, **asdict(d))
            fila.operacion = ops[d.operacion_id]
            fila.save(_servicio=_MEDICION)

        # El cero determinista no convierte una llamada sin datos en una llamada gratuita.
        llamadas = [d for d in self.detalles if d.etapa != 'redactor'] or self.detalles

        def suma(campo):
            valores = [v for d in llamadas if (v := getattr(d, campo)) is not None]
            return sum(valores) if valores else None

        costo = suma('costo_cop')
        registrar_costo_intento(
            run, intento=run.intentos, costo_api=costo, estimado=costo is not None,
            costo_compute=Decimal('0.00') if costo is not None else None,
            tokens_entrada=suma('tokens_entrada'), tokens_salida=suma('tokens_salida'),
            tokens_totales=suma('tokens_totales'), parcial=any(d.parcial for d in self.detalles),
            duracion_ms=sum(d.duracion_ms for d in self.detalles) if self.detalles else None,
        )
        self._cerrado = True
