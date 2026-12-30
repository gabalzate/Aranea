"""Cierre atómico de una auditoría interna T5; no recibe datos de formularios."""

from dataclasses import asdict

from django.db import transaction

from productos.models import Operacion

from .auditor import Auditoria
from .fuentes import guardar_fuentes
from .models import Aseveracion, OperacionPiloto, Piloto
from .privacidad import PilotBlocked, PilotScope, _closed
from .redactor import proyectar, redactar
from .reutilizacion import capturar_dependencias


def _ficha(atomo):
    admitida = proyectar(atomo, Aseveracion.Certeza.HIPOTESIS)
    return dict(asdict(atomo), hallazgos=[asdict(h) for h in atomo.hallazgos],
                propuesta=redactar(admitida) if admitida else None)


def _fuentes(hallazgos):
    # T2 conserva una observación por edición; la ficha conserva cada pasaje.
    vistos = set()
    for h in hallazgos:
        fuente = h['fuente']
        identificador = fuente['identificador'].strip()
        if identificador.lower().startswith('doi:'):
            identificador = identificador.lower()
        clave = identificador, fuente['version_fuente'].strip()
        if clave not in vistos:
            vistos.add(clave)
            yield dict(fuente, **{k: h[k] for k in ('alimento', 'tratamiento', 'resultado', 'limites')})


@_closed
@transaction.atomic
def registrar_operacion(auditoria: Auditoria, *, empresa_id: int) -> OperacionPiloto:
    """Repetir la misma captura devuelve el cierre; otra auditoría no lo reemplaza."""
    scope = auditoria.scope
    if type(empresa_id) is not int or type(scope) is not PilotScope or empresa_id != scope.empresa_id:
        raise PilotBlocked
    piloto = (Piloto.objects.select_for_update().select_related('ejecucion', 'version__producto')
              .get(empresa_id=empresa_id, version_id=scope.version_id, ejecucion_id=scope.ejecucion_id))
    run = piloto.ejecucion
    if run.revisiones.exists() or not (run.modelo_investigacion or '').strip():
        raise PilotBlocked
    op = Operacion.objects.select_for_update().get(
        pk=scope.operacion_id, empresa_id=empresa_id, version_id=scope.version_id)
    scope.topics()  # Revalida también el diagnóstico en curso y todos los hijos de la versión.
    fichas = [_ficha(a) for a in auditoria.atomos]
    previo = piloto.operaciones.filter(operacion=op).first()
    claims = run.aseveraciones.filter(operacion=op)
    if previo:
        actuales = list(claims.filter(empresa_id=empresa_id).order_by('pk').values_list('pk', 'texto'))
        esperadas = [(f['aseveracion_id'], f['texto']) for f in previo.atomos]
        if (previo.empresa_id != empresa_id or actuales != esperadas or claims.count() != len(actuales)
                or previo.atomos != [dict(f, aseveracion_id=pk) for f, (pk, _) in zip(fichas, actuales, strict=True)]):
            raise PilotBlocked
        return previo
    if claims.exists():
        raise PilotBlocked
    for ficha in fichas:
        claim = Aseveracion.objects.create(
            empresa_id=empresa_id, ejecucion=run, operacion=op, texto=ficha['texto'],
            procedencia=Aseveracion.Procedencia.BIBLIOGRAFICA, certeza=Aseveracion.Certeza.HIPOTESIS,
            verificacion=Aseveracion.Verificacion.PENDING,
        )
        capturar_dependencias(claim)
        guardar_fuentes(claim, _fuentes(ficha['hallazgos']), empresa_id=empresa_id,
                        ejecucion_id=run.pk, version_id=scope.version_id)
        ficha['aseveracion_id'] = claim.pk
    return OperacionPiloto.objects.create(empresa_id=empresa_id, piloto=piloto, operacion=op, atomos=fichas)
