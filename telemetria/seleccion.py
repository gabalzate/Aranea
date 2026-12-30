"""Global NaN model preference. No credentials or provider URLs are stored."""

import re

from django.core.exceptions import ValidationError

from investigacion.config import get_settings

from .models import SeleccionModelo

_IDENTIFICADOR = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._:-]*(?:/[a-zA-Z0-9][a-zA-Z0-9._:-]*)?")


def modelo_actual() -> str:
    # No process cache: the worker and the web server are separate processes.
    elegido = SeleccionModelo.objects.order_by("-pk").values_list("nombre", flat=True).first()
    return elegido or get_settings().nan_model


def modelos_disponibles() -> list[str]:
    nombres = SeleccionModelo.objects.values_list("nombre", flat=True).distinct()
    return sorted({get_settings().nan_model, *nombres})


def seleccionar_modelo(nombre: str) -> None:
    """Check syntax locally, not availability or price at the provider."""
    if (
        not isinstance(nombre, str)
        or len(nombre) > 128
        or not _IDENTIFICADOR.fullmatch(nombre)
        or nombre == get_settings().nan_embedding_model
    ):
        raise ValidationError("Indica un identificador de modelo de investigación válido.")
    SeleccionModelo.objects.create(nombre=nombre)
