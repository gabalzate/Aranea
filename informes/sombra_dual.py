"""Experimento aislado; no es un proveedor del motor persistente."""
from dataclasses import asdict, dataclass

from pydantic_ai.models import Model
from pydantic_ai.models.wrapper import WrapperModel

from investigacion.research import ResearchClients

from .auditor import auditar
from .investigador import investigar
from .medicion_piloto import Detalle, MedidorPiloto
from .motor_piloto import ResultadoSombra, _pendientes
from .privacidad import PilotBlocked, _closed
from .registro_piloto import _ficha


INVESTIGADOR = 'qwen4-35b-a3b'
AUDITOR = 'qwen4-max'


@dataclass(frozen=True)
class DetalleDual(Detalle):
    modelo: str | None


class _ModeloFijado(WrapperModel):
    """Verifica la identidad declarada en cada respuesta, también en reparaciones."""

    def __init__(self, modelo: Model, esperado: str):
        if not isinstance(modelo, Model) or modelo.model_name != esperado:
            raise PilotBlocked
        super().__init__(modelo)
        self.esperado = esperado

    async def request(self, messages, model_settings, model_request_parameters):
        if self.model_name != self.esperado:
            raise PilotBlocked
        respuesta = await super().request(messages, model_settings, model_request_parameters)
        if respuesta.model_name != self.esperado:
            raise PilotBlocked
        return respuesta


@_closed
def sombra_dual(ejecucion, *, investigador: Model, auditor: Model, clientes: ResearchClients):
    """Solo para diagnósticos sintéticos en una base efímera. No registra resultados."""
    if ejecucion.modelo_investigacion != INVESTIGADOR:
        raise PilotBlocked
    investigador = _ModeloFijado(investigador, INVESTIGADOR)
    auditor = _ModeloFijado(auditor, AUDITOR)
    medicion = MedidorPiloto(ejecucion, sombra=True)
    resultados = []
    pendientes = list(_pendientes(ejecucion, set()))
    for op, scope in pendientes:
        with medicion.etapa(op, 'investigador') as uso:
            lote = investigar(scope, clients=clientes, model=investigador, usage=uso)
        with medicion.etapa(op, 'auditor') as uso:
            revision = auditar(lote, model=auditor, usage=uso)
        with medicion.etapa(op, 'redactor'):
            fichas = tuple(_ficha(atomo) for atomo in revision.atomos)
            resultados.append(ResultadoSombra(revision, fichas, lote.usage))

    modelos = {'investigador': INVESTIGADOR, 'auditor': AUDITOR, 'redactor': None}
    detalles = tuple(DetalleDual(**asdict(d), modelo=modelos[d.etapa]) for d in medicion.detalles)
    return tuple(resultados), detalles
