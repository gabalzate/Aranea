"""Scoped, write-once source sets. Scope IDs must come from trusted context."""

from django.core.exceptions import ValidationError
from django.db import transaction

from productos.models import Operacion, Version

from .models import Aseveracion, EjecucionAnalisis, FuenteAseveracion


_FIELDS = {
    "identificador", "version_fuente", "acceso", "verificacion",
    "ubicacion", "pasaje", "alimento", "tratamiento", "resultado", "limites",
}


def _scope(claim, empresa_id, ejecucion_id, version_id):
    error = ValidationError("La aseveración no corresponde al contexto solicitado.")
    if (
        not isinstance(claim, Aseveracion)
        or claim._state.adding
        or claim.empresa_id != empresa_id
        or claim.ejecucion_id != ejecucion_id
        or not all(type(pk) is int for pk in (claim.pk, empresa_id, ejecucion_id, version_id))
    ):
        raise error

    try:
        stored = (
            Aseveracion.objects.select_for_update()
            .select_related("ejecucion__version__producto")
            .get(
                pk=claim.pk, empresa_id=empresa_id, ejecucion_id=ejecucion_id,
                ejecucion__empresa_id=empresa_id, ejecucion__version_id=version_id,
                ejecucion__version__empresa_id=empresa_id,
                ejecucion__version__producto__empresa_id=empresa_id,
            )
        )
    except Aseveracion.DoesNotExist:
        raise error from None
    if stored.operacion_id != claim.operacion_id or stored.texto != claim.texto:
        raise error
    # PostgreSQL cannot lock the nullable side of an outer join.
    if stored.operacion_id is not None and not Operacion.objects.select_for_update().filter(
        pk=stored.operacion_id, empresa_id=empresa_id, version_id=version_id
    ).exists():
        raise error

    scope = dict(
        aseveracion_id=stored.pk, empresa_id=empresa_id,
        ejecucion_id=ejecucion_id, version_id=version_id,
    )
    return stored.ejecucion, scope


def _source(data, scope):
    if (
        not isinstance(data, dict)
        or data.keys() - _FIELDS
        or not all(isinstance(value, str) for value in data.values())
    ):
        raise ValidationError("Datos de fuente no válidos.")
    values = {key: value.strip() for key, value in data.items()}
    row = FuenteAseveracion(**scope, **values)
    if row.identificador.lower().startswith("doi:"):
        row.identificador = row.identificador.lower()
    row.full_clean()
    if row.acceso == row.Acceso.METADATOS:
        if row.pasaje or row.ubicacion:
            raise ValidationError("Los metadatos no documentan un pasaje.")
    elif not row.pasaje or not row.ubicacion:
        raise ValidationError("Indique el pasaje permitido y su ubicación exacta.")
    return row


@transaction.atomic
def guardar_fuentes(aseveracion, fuentes, *, empresa_id, ejecucion_id, version_id):
    """Insert a complete set exactly once, before report review."""
    run, scope = _scope(aseveracion, empresa_id, ejecucion_id, version_id)
    if (
        run.estado != EjecucionAnalisis.Estado.EJECUTANDO
        or run.version.estado == Version.Estado.ARCHIVADA
        or run.revisiones.exists()
        or FuenteAseveracion.objects.filter(aseveracion_id=scope["aseveracion_id"]).exists()
    ):
        raise ValidationError("No se pueden registrar fuentes en esta etapa.")
    rows = [_source(data, scope) for data in fuentes]
    identities = {(row.identificador, row.version_fuente) for row in rows}
    if not rows or len(identities) != len(rows):
        raise ValidationError("Indique una o más fuentes sin duplicados.")
    return FuenteAseveracion.objects.bulk_create(rows)


@transaction.atomic
def leer_fuentes(aseveracion, *, empresa_id, ejecucion_id, version_id):
    """Return a materialized set, including for closed runs."""
    _, scope = _scope(aseveracion, empresa_id, ejecucion_id, version_id)
    return list(FuenteAseveracion.objects.filter(**scope).order_by("pk"))
