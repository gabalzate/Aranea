"""Control the single continuous research process, never execute jobs in HTTP."""

import logging
import subprocess
import sys
from contextlib import closing, contextmanager
from datetime import timedelta
from threading import Thread

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.db.models import TextChoices
from django.db.models.functions import Now
from procrastinate.contrib.django.models import ProcrastinateWorker

logger = logging.getLogger(__name__)
_LOCK = (0x4152414E, 1)  # PostgreSQL two-int namespace: ARAN / research.
_START = "motor:arranque"


class EstadoMotor(TextChoices):
    DETENIDO = "detenido", "Detenido"
    INICIANDO = "iniciando", "Iniciando…"
    SIN_SENAL = "sin_senal", "Esperando señal"
    ACTIVO = "activo", "Activo"
    EXTERNO = "externo", "Trabajador externo"
    SUPERVISADO = "supervisado", "Gestión externa"
    FALLO = "fallo", "Error de inicio"


@contextmanager
def reserva_motor():
    # Keep a dedicated session, not a transaction or a job's DB connection.
    # Exiting (even on a crash) releases the database-wide reservation.
    with closing(connection.copy()) as owner:
        with owner.cursor() as cursor:
            cursor.execute("SELECT pg_try_advisory_lock(%s, %s)", _LOCK)
            acquired = cursor.fetchone()[0]
        yield acquired


def hay_trabajador():
    # Procrastinate's default heartbeat is 10 s and stale threshold is 30 s.
    return ProcrastinateWorker.objects.filter(
        last_heartbeat__gt=Now() - timedelta(seconds=30)
    ).exists()


def estado_motor():
    with connection.cursor() as cursor:
        cursor.execute(
            """SELECT EXISTS (SELECT 1 FROM pg_locks
               WHERE locktype = 'advisory' AND granted AND objsubid = 2
                 AND database = (SELECT oid FROM pg_database WHERE datname = current_database())
                 AND classid = %s AND objid = %s)""",
            _LOCK,
        )
        managed = cursor.fetchone()[0]
    if hay_trabajador():
        # External worker heartbeats carry no queue identifier.
        return EstadoMotor.ACTIVO if managed else EstadoMotor.EXTERNO
    if managed:
        return EstadoMotor.SIN_SENAL
    if not settings.ARANEA_MOTOR_WEB:
        return EstadoMotor.SUPERVISADO
    return cache.get(_START, EstadoMotor.DETENIDO)


def _recoger(child):
    # Reap the detached process while this web instance is still alive.
    code = child.wait()
    if code:
        logger.error("Research worker exited with status %s", code)
        cache.set(_START, EstadoMotor.FALLO, timeout=30)
    else:
        cache.delete(_START)


def iniciar_motor():
    # The short web debounce is only for feedback. The child takes the actual
    # inter-process lock, including across simultaneous requests and restarts.
    if not settings.ARANEA_MOTOR_WEB:
        return False
    estado = estado_motor()
    if estado == EstadoMotor.FALLO:
        cache.delete(_START)
    elif estado != EstadoMotor.DETENIDO:
        return False
    if not cache.add(_START, EstadoMotor.INICIANDO, timeout=15):
        return False
    try:
        child = subprocess.Popen(
            [sys.executable, str(settings.BASE_DIR / "manage.py"), "motor_investigacion"],
            cwd=settings.BASE_DIR,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        cache.delete(_START)
        raise
    Thread(target=_recoger, args=(child,), daemon=True).start()
    return True
