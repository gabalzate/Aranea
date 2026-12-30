"""Local process ideas, not validated recommendations or research."""

import re


_ACCION = re.compile(
    r"\b(?:"
    r"(?P<mezcla>mezcl|batir|batid|bato\b|agit|licu)"
    r"|(?P<envase>envas|embotell|empac|empaquet|sell[ao])"
    r"|(?P<dorado>tost|tuest|horne)"
    r"|(?P<espera>enfr|repos|ferment)"
    r"|(?P<adicion>añad|agreg|incorpor))"
)


def idea_para_paso(operacion, ingredientes):
    """Use the first recognized action, searching the explicit type first."""
    texto = f"{operacion.tipo} {operacion.descripcion}".casefold()
    if not texto.strip():
        return (
            "¿Qué cambia entre el inicio y el final de este paso? "
            "Identifica la acción que produce ese cambio."
        )
    match = _ACCION.search(texto)
    accion = match.lastgroup if match else None
    if accion == "mezcla":
        return "Usa la misma referencia de textura para comparar la mezcla entre lotes."
    if accion == "envase":
        return "Incorpora una revisión del cierre del envase antes de pasar al siguiente paso."
    if accion == "dorado":
        return "Compara el color final con una fotografía de referencia bajo la misma luz."
    if accion == "espera":
        return "Elige una señal que puedas comprobar en cada lote para terminar la espera."
    if accion == "adicion":
        if ingredientes:
            return "Fija el orden de incorporación de los ingredientes que uses en este paso."
        return "Registra en la fórmula lo que añades para poder repetir el proceso."
    return "Elige un cambio observable que te permita reconocer el final del paso en cada lote."
