"""Ontology-version capture for analysis executions."""

from typing import TYPE_CHECKING

from ontologia.models import VersionOntologia

if TYPE_CHECKING:
    from .models import EjecucionAnalisis


def version_ontologia_activa() -> VersionOntologia | None:
    """Return the certified ontology snapshot currently in use, if any."""
    return (
        VersionOntologia.objects.filter(estado=VersionOntologia.Estado.ACTIVA)
        .order_by("-numero")
        .first()
    )


def capturar_version_ontologia(ejecucion: "EjecucionAnalisis") -> None:
    """Record the active shared ontology once without changing tenant ownership."""
    if ejecucion.version_ontologia_id is not None:
        return
    ejecucion.version_ontologia = version_ontologia_activa()
    ejecucion.save(update_fields=["version_ontologia"])
