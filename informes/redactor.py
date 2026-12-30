"""Propuestas literales para revisión humana, sin efectos externos."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .auditor import Atomo


# Valores admitidos de Aseveracion.Certeza, sin importar Django.
_ETIQUETAS = {
    'hipotesis': 'Hipótesis',
    'plausible': 'Plausible',
    'probable': 'Probable',
    'confirmada': 'Confirmada',
}


@dataclass(frozen=True, slots=True, repr=False)
class Referencia:
    identificador: str
    version_fuente: str
    ubicacion: str
    alimento: str
    tratamiento: str
    resultado: str
    limites: str


@dataclass(frozen=True, slots=True, repr=False)
class Admitida:
    texto: str
    certeza: str
    referencias: tuple[Referencia, ...]


def proyectar(atomo: 'Atomo', certeza: str) -> Admitida | None:
    """Reduce un átomo del auditor o lo reserva para revisión sin propuesta."""
    if not isinstance(certeza, str) or certeza not in _ETIQUETAS:
        return None
    # Un punto no garantiza el fin de oración (p. ej., «aprox. 10»).
    if not atomo.elegible or atomo.original != atomo.texto or not atomo.texto.strip():
        return None

    referencias = []
    for h in atomo.hallazgos:
        if h.respaldo in ('insuficiente', 'inaccesible'):
            continue
        fuente = h.fuente
        if (h.respaldo != 'directo' or h.aplicabilidad != 'coincide'
                or fuente.acceso not in ('resumen', 'texto_completo')
                or not fuente.pasaje.strip()):
            return None
        datos = (fuente.identificador, fuente.version_fuente, fuente.ubicacion,
                 h.alimento, h.tratamiento, h.resultado, h.limites)
        if not all(valor.strip() for valor in datos):
            return None
        referencias.append(Referencia(*datos))
    return Admitida(atomo.texto, str(certeza), tuple(referencias))


def redactar(admitida: Admitida) -> str:
    """Genera únicamente la propuesta canónica de una ficha admitida."""
    lineas = [f'{_ETIQUETAS[admitida.certeza]}: {admitida.texto}']
    for r in admitida.referencias:
        lineas.append(f'Fuente: {r.identificador} · Versión: {r.version_fuente} · '
                      f'Ubicación: {r.ubicacion}')
        lineas.append(f'Alimento: {r.alimento} · Tratamiento: {r.tratamiento} · '
                      f'Resultado: {r.resultado} · Límites: {r.limites}')
    return '\n'.join(lineas)


def verificar(admitida: Admitida, propuesta: str) -> bool:
    """Compara con la ficha de confianza, sin normalizar ni aprobar."""
    return type(propuesta) is str and propuesta == redactar(admitida)
