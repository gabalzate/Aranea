"""Direcciones efímeras y solicitudes estructuradas del piloto científico."""

import json
from collections.abc import Callable
from typing import TYPE_CHECKING, TypeVar

from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.exceptions import OutputRetriesExceeded, ToolRetriesExceeded
from pydantic_ai.models import Model
from pydantic_ai.usage import RunUsage

from .privacidad import PilotBlocked, _closed

if TYPE_CHECKING:
    from .investigador import Fuente

_Respuesta = TypeVar('_Respuesta', bound=BaseModel)
_Resultado = TypeVar('_Resultado')


class FormaInvalida(Exception):
    """Solo errores de estructura; nunca privacidad, transporte o desacuerdo científico."""


def indexar(documentos: tuple[tuple['Fuente', ...], ...]) -> dict[str, tuple[int, 'Fuente']]:
    """El identificador pertenece solo a este corpus, no sustituye al DOI ni a la ubicación."""
    return {
        f'D{doc + 1}F{n}': (doc, fuente)
        for doc, documento in enumerate(documentos)
        for n, fuente in enumerate(documento, start=1)
    }


def pasajes(mapa: dict[str, tuple[int, 'Fuente']]) -> dict[str, str]:
    return {clave: fuente.pasaje for clave, (_, fuente) in mapa.items()}


@_closed
def pedir(*, model: Model, usage: RunUsage, esquema: type[_Respuesta], instrucciones: str,
          datos: dict, comprobar: Callable[[], None], validar: Callable[[_Respuesta], _Resultado],
          reparar: bool = True) -> _Resultado:
    """Una conversación por llamada. Una reparación dirigida no inicia otra reparación."""
    prompt = json.dumps(datos, ensure_ascii=False)
    if len(prompt) > 160_000:
        raise PilotBlocked
    for intento in range(2 if reparar else 1):
        guia = instrucciones
        if intento:
            guia += ('\nRevisa la estructura exigida antes de responder. Usa exactamente los '
                     'campos solicitados y conserva todos los límites de la evidencia.')
        agente = Agent(model=model, instructions=guia, output_type=esquema, retries=0)
        comprobar()
        try:
            respuesta = agente.run_sync(prompt, usage=usage).output
        except (OutputRetriesExceeded, ToolRetriesExceeded):
            # Sin herramientas de función, un nombre desconocido es un error de formato.
            continue
        finally:
            comprobar()
        try:
            return validar(respuesta)
        except FormaInvalida:
            continue
    raise PilotBlocked
