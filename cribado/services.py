"""Export and import services for external molecular screening."""

import csv
import hashlib
import hmac
import io
import json
import zipfile
from decimal import Decimal, InvalidOperation

from django.db import transaction

from .models import ParCribado, SolicitudCribado

_RESULT_FIELDS = (
    "compuesto",
    "diana",
    "puntuacion",
    "funcion_puntuacion",
    "semilla",
    "exhaustividad",
    "veredicto_redocking",
    "estado",
)


def _json_bytes(value):
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True).encode(
        "utf-8"
    )


def _build_archive(solicitud):
    # Only docking parameters are exported; cluster credentials have no field
    # in this app and are never part of the handoff.
    parametros = {
        key: solicitud.parametros[key]
        for key in ("funciones_puntuacion", "semillas", "exhaustividad")
        if key in solicitud.parametros
    }
    manifest = {
        "package_id": solicitud.package_id,
        "solicitud_id": solicitud.pk,
        "version_id": solicitud.version_id,
        # The ontology/acervo layer is deferred; there is no ontology version
        # to link yet, but the contract already reserves its identifier.
        "ontology_version_id": None,
        "parametros": parametros,
    }
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr("manifest.json", _json_bytes(manifest))
        bundle.writestr("ligands.json", _json_bytes(solicitud.ligandos))
        bundle.writestr("targets.json", _json_bytes(solicitud.dianas))
    return archive.getvalue()


def exportar_paquete(solicitud):
    """Return the screening ZIP bytes and advance solicitada to exportada."""
    with transaction.atomic():
        locked = (
            SolicitudCribado.objects.select_for_update()
            .select_related("version")
            .get(pk=solicitud.pk)
        )
        if locked.estado not in {
            SolicitudCribado.Estado.SOLICITADA,
            SolicitudCribado.Estado.EXPORTADA,
            SolicitudCribado.Estado.EN_EJECUCION_EXTERNA,
        }:
            raise ValueError(
                "Solo puede exportarse una solicitud pendiente de resultados."
            )
        archive = _build_archive(locked)
        if locked.estado == SolicitudCribado.Estado.SOLICITADA:
            locked.transition_to(SolicitudCribado.Estado.EXPORTADA)
        solicitud.estado = locked.estado
        return archive


def _decode_payload(data):
    if isinstance(data, dict):
        return data
    if hasattr(data, "read"):
        data = data.read()
    if isinstance(data, bytes):
        try:
            data = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("El archivo de resultados debe usar UTF-8.") from exc
    if not isinstance(data, str):
        raise ValueError("Los resultados deben ser un objeto JSON o texto CSV/JSON.")
    text = data.strip()
    if not text:
        raise ValueError("El archivo de resultados está vacío.")
    if text.startswith("{"):
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError("El JSON de resultados no es válido.") from exc

    reader = csv.DictReader(io.StringIO(text, newline=""))
    rows = list(reader)
    if not rows or reader.fieldnames is None:
        raise ValueError("El CSV debe incluir una cabecera y al menos un resultado.")
    if None in rows[0]:
        raise ValueError("El CSV contiene más valores que columnas.")
    required = {"package_id", "version_id", "checksum", *_RESULT_FIELDS}
    missing = required.difference(reader.fieldnames)
    if missing:
        raise ValueError(
            "El CSV no incluye las columnas requeridas: " + ", ".join(sorted(missing))
        )
    package_id = rows[0]["package_id"]
    version_id = rows[0]["version_id"]
    checksum = rows[0]["checksum"]
    resultados = []
    for row in rows:
        if (
            row["package_id"] != package_id
            or row["version_id"] != version_id
            or row["checksum"] != checksum
        ):
            raise ValueError(
                "Todas las filas del CSV deben compartir paquete, versión y checksum."
            )
        resultados.append({field: row[field] for field in _RESULT_FIELDS})
    return {
        "package_id": package_id,
        "version_id": version_id,
        "resultados": resultados,
        "checksum": checksum,
    }


def _optional_integer(value, field):
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ValueError(f"El campo {field} debe ser un número entero.")
    try:
        converted = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"El campo {field} debe ser un número entero.") from exc
    if isinstance(value, float) and not value.is_integer():
        raise ValueError(f"El campo {field} debe ser un número entero.")
    return converted


def _normalize_result(row):
    if not isinstance(row, dict):
        raise ValueError("Cada resultado debe ser un objeto.")
    compuesto = str(row.get("compuesto") or "").strip()
    diana = str(row.get("diana") or "").strip()
    if not compuesto or not diana:
        raise ValueError("Cada resultado debe incluir compuesto y diana.")
    raw_score = row.get("puntuacion")
    if raw_score is None or raw_score == "":
        raise ValueError("Cada resultado debe incluir puntuacion.")
    try:
        score = Decimal(str(raw_score))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("La puntuacion debe ser un número decimal.") from exc
    if not score.is_finite():
        raise ValueError("La puntuacion debe ser un número decimal finito.")
    if score.as_tuple().exponent < -4 or score >= 1000000 or score <= -1000000:
        raise ValueError("La puntuacion admite seis enteros y cuatro decimales.")

    funcion = str(row.get("funcion_puntuacion") or "vina")
    if funcion not in ParCribado.FuncionPuntuacion.values:
        raise ValueError("La funcion_puntuacion debe ser vina o vinardo.")
    veredicto = str(row.get("veredicto_redocking") or "")
    if veredicto not in {"", *ParCribado.VeredictoRedocking.values}:
        raise ValueError("El veredicto_redocking no es válido.")
    estado = str(row.get("estado") or ParCribado.Estado.IMPORTADO)
    if estado not in ParCribado.Estado.values:
        raise ValueError("El estado del par no es válido.")
    return {
        "compuesto": compuesto,
        "diana": diana,
        "puntuacion": format(score, "f"),
        "funcion_puntuacion": funcion,
        "semilla": _optional_integer(row.get("semilla"), "semilla"),
        "exhaustividad": _optional_integer(
            row.get("exhaustividad"), "exhaustividad"
        ),
        "veredicto_redocking": veredicto,
        "estado": estado,
    }


def _normalize_payload(data):
    payload = _decode_payload(data)
    if not isinstance(payload, dict):
        raise ValueError("El JSON de resultados debe ser un objeto.")
    package_id = str(payload.get("package_id") or "").strip()
    if not package_id:
        raise ValueError("El resultado debe incluir package_id.")
    try:
        version_id = int(payload.get("version_id"))
    except (TypeError, ValueError) as exc:
        raise ValueError("El resultado debe incluir un version_id entero.") from exc
    rows = payload.get("resultados")
    if not isinstance(rows, list) or not rows:
        raise ValueError("El resultado debe incluir una lista de resultados no vacía.")
    body = {
        "package_id": package_id,
        "version_id": version_id,
        "resultados": [_normalize_result(row) for row in rows],
    }
    checksum = str(payload.get("checksum") or "").lower()
    return body, checksum


def _checksum(body):
    canonical = json.dumps(
        body, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def importar_resultados(solicitud, data):
    """Import one checksummed JSON/CSV delivery and return new pair count.

    The checksum is SHA-256 of the canonical UTF-8 JSON object containing
    package_id, version_id and resultados (without checksum), with sorted keys
    and no insignificant whitespace. A row-level lock makes retries idempotent.
    """
    body, provided_checksum = _normalize_payload(data)
    expected_checksum = _checksum(body)
    if not hmac.compare_digest(provided_checksum, expected_checksum):
        raise ValueError("El checksum de los resultados no es válido.")

    with transaction.atomic():
        locked = SolicitudCribado.objects.select_for_update().get(pk=solicitud.pk)
        if body["package_id"] != locked.package_id:
            raise ValueError("El package_id no coincide con la solicitud.")
        if body["version_id"] != locked.version_id:
            raise ValueError("El version_id no coincide con la solicitud.")
        if locked.checksum_resultados:
            if hmac.compare_digest(
                locked.checksum_resultados, expected_checksum
            ):
                solicitud.estado = locked.estado
                return 0
            raise ValueError(
                "La solicitud ya tiene una entrega de resultados diferente."
            )
        if locked.estado not in {
            SolicitudCribado.Estado.EXPORTADA,
            SolicitudCribado.Estado.EN_EJECUCION_EXTERNA,
        }:
            raise ValueError(
                "La solicitud debe estar exportada antes de importar resultados."
            )
        if locked.estado == SolicitudCribado.Estado.EXPORTADA:
            locked.transition_to(SolicitudCribado.Estado.EN_EJECUCION_EXTERNA)
        for row in body["resultados"]:
            ParCribado.objects.create(
                solicitud=locked,
                empresa=locked.empresa,
                **row,
            )
        locked.checksum_resultados = expected_checksum
        locked.save(update_fields=["checksum_resultados"])
        locked.transition_to(SolicitudCribado.Estado.IMPORTADA)
        solicitud.estado = locked.estado
        solicitud.checksum_resultados = locked.checksum_resultados
        return len(body["resultados"])
