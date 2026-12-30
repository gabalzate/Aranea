"""Procrastinate entry points for resumable, tenant-scoped research pipelines."""

import logging

from django.db import transaction
from procrastinate import RetryStrategy, exceptions
from procrastinate.contrib.django import app

from atributos.pipeline import generar_atributos
from composicion.pipeline import calcular_composicion, generar_mejoras
from investigacion.config import get_settings
from productos.models import Version

from .models import EjecucionAnalisis
from .pipeline import ejecutar_diagnostico

logger = logging.getLogger(__name__)

RESEARCH_QUEUE = "research"
# Only errors raised while loading task inputs reach Procrastinate's retry
# policy. Pipeline failures are contained below to avoid repeating research.
INPUT_RETRY = RetryStrategy(max_attempts=3, wait=60)


def _diagnosis_lock(ejecucion_id: int) -> str:
    return f"diagnosis:{ejecucion_id}"


def enqueue_diagnosis(ejecucion: EjecucionAnalisis) -> int | None:
    """Defer one pending diagnosis, tolerating an already-waiting duplicate.

    The caller wraps execution creation and this defer in one transaction. The
    nested savepoint contains a queueing-lock uniqueness violation without
    rolling back the request. Execution locks also serialize jobs that were
    deferred separately after the first job left the waiting state.
    """
    if ejecucion.estado != EjecucionAnalisis.Estado.PENDIENTE:
        return None

    lock = _diagnosis_lock(ejecucion.pk)
    try:
        with transaction.atomic():
            return ejecutar_diagnostico_task.configure(
                lock=lock,
                queueing_lock=lock,
            ).defer(ejecucion_id=ejecucion.pk, **(
                {'solo_pendiente': True} if hasattr(ejecucion, 'piloto') else {}
            ))
    except exceptions.AlreadyEnqueued:
        return None


def _active_version_execution(version_id: int, execution_type: str):
    """Return a non-failed execution that makes a version task a duplicate."""
    return (
        EjecucionAnalisis.objects.filter(
            version_id=version_id,
            tipo=execution_type,
        )
        .exclude(estado=EjecucionAnalisis.Estado.FALLIDA)
        .order_by("pk")
        .first()
    )


# Pipelines record `fallida` and their resumable state before re-raising. We
# contain that exception instead of automatically repeating external research;
# operators can explicitly defer a failed diagnosis again to resume it.
@app.task(queue=RESEARCH_QUEUE, retry=INPUT_RETRY)
def ejecutar_diagnostico_task(ejecucion_id: int, solo_pendiente: bool = False):
    """Run a pending or failed diagnosis once, skipping active/completed runs."""
    ejecucion = EjecucionAnalisis.objects.select_related(
        "version__producto", "empresa", "piloto"
    ).get(
        pk=ejecucion_id,
        tipo=EjecucionAnalisis.Tipo.DIAGNOSTICO,
    )
    if solo_pendiente and ejecucion.estado != EjecucionAnalisis.Estado.PENDIENTE:
        return None
    if ejecucion.estado in {
        EjecucionAnalisis.Estado.EJECUTANDO,
        EjecucionAnalisis.Estado.COMPLETADA,
    }:
        return None

    piloto = hasattr(ejecucion, 'piloto')
    try:
        return ejecutar_diagnostico(ejecucion)
    except Exception:
        if piloto:
            logger.error('Investigación no disponible.')
            return None
        logger.exception(
            "Diagnosis execution %s failed; its pipeline failure state was retained.",
            ejecucion_id,
        )
        return None


@app.task(queue=RESEARCH_QUEUE, retry=INPUT_RETRY)
def calcular_composicion_task(version_id: int):
    """Calculate composition unless this version already has an active run."""
    if _active_version_execution(
        version_id, EjecucionAnalisis.Tipo.COMPOSICION
    ) is not None:
        return None
    version = Version.objects.select_related("producto", "empresa").get(pk=version_id)
    try:
        return calcular_composicion(version)
    except Exception:
        logger.exception("Composition for version %s failed.", version_id)
        return None


@app.task(queue=RESEARCH_QUEUE, retry=INPUT_RETRY)
def generar_mejoras_task(version_id: int, modelo: str | None = None):
    """Generate improvements unless this version already has an active run."""
    if _active_version_execution(version_id, EjecucionAnalisis.Tipo.MEJORAS) is not None:
        return None
    version = Version.objects.select_related("producto", "empresa").get(pk=version_id)
    try:
        # Jobs queued before snapshots used the configured NaN default.
        return generar_mejoras(version, modelo=modelo or get_settings().nan_model)
    except Exception:
        logger.exception("Improvements for version %s failed.", version_id)
        return None


@app.task(queue=RESEARCH_QUEUE, retry=INPUT_RETRY)
def generar_atributos_task(version_id: int):
    """Generate attributes unless this version already has an active run."""
    if _active_version_execution(version_id, EjecucionAnalisis.Tipo.ATRIBUTOS) is not None:
        return None
    version = Version.objects.select_related("producto", "empresa").get(pk=version_id)
    try:
        return generar_atributos(version)
    except Exception:
        logger.exception("Attributes for version %s failed.", version_id)
        return None
