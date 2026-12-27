"""Spanish labels for internal report and verification state values."""

from urllib.parse import urlsplit

from django import template

register = template.Library()

_LABELS = {
    "pendiente": "Pendiente",
    "ejecutando": "Ejecutando",
    "fallida": "Fallida",
    "completada": "Completada",
    "en_cola": "En cola",
    "en_revision": "En revisión",
    "devuelta": "Devuelta",
    "publicada": "Publicada",
    "sustituida": "Sustituida",
    "invalidada": "Invalidada",
    "verificada": "Verificada",
    "observada": "Observada",
    "no_aplica": "No aplica",
    "verified": "Verificada",
    "mismatch": "No coincide",
    "pending": "Pendiente",
}


@register.filter
def informe_label(value):
    """Translate a stored state value without changing its public code."""
    return _LABELS.get(value, value)


@register.filter
def safe_source_url(value):
    """Return only HTTP(S) source URLs for use as link targets."""
    if not value:
        return ""
    try:
        scheme = urlsplit(str(value)).scheme.lower()
    except (TypeError, ValueError):
        return ""
    return value if scheme in {"http", "https"} else ""
