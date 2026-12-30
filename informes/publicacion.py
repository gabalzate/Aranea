"""Revisión privada del piloto. Ningún texto de formulario llega al snapshot."""

from hashlib import sha256
import json

from django.db import transaction
from django.utils import timezone

from cuentas.models import Usuario
from productos.models import Operacion, Version
from . import models as m
from .auditor import Atomo, Hallazgo
from .investigador import Fuente
from .privacidad import PilotBlocked, _closed
from .redactor import proyectar, verificar
from .registro_piloto import _fuentes

D = m.DictamenPiloto
R = m.RevisionInforme


def _exigir(condicion):
    if not condicion:
        raise PilotBlocked


def _version(datos):
    return sha256(json.dumps(datos, sort_keys=True).encode()).hexdigest()


def _contexto(usuario, revision_id, estados):
    _exigir(usuario.is_authenticated and usuario.is_active and usuario.is_superuser)
    piloto = m.Piloto.objects.select_for_update(of=('self',)).get(ejecucion__revisiones=revision_id)
    rev = R.objects.select_for_update().get(pk=revision_id, empresa_id=piloto.empresa_id,
                                           ejecucion_id=piloto.ejecucion_id, estado__in=estados)
    Usuario.objects.select_for_update().get(pk=usuario.pk, is_active=True, is_superuser=True)
    run = m.EjecucionAnalisis.objects.select_for_update().select_related('version__producto').get(
        pk=piloto.ejecucion_id, empresa_id=piloto.empresa_id, tipo='diagnostico', estado='completada',
        version_id=piloto.version_id, version__empresa_id=piloto.empresa_id,
        version__producto__empresa_id=piloto.empresa_id, version__estado=Version.Estado.CONGELADA)
    _exigir((run.modelo_investigacion or '').strip() and run.revisiones.order_by('-pk').first() == rev)
    return piloto, rev, run


def _admisible(claim, ficha, piloto):
    fuentes = list(claim.fuentes.select_for_update().order_by('pk'))
    identidad = claim.verificacion in ('pending', 'verified')
    for fuente, datos in zip(fuentes, _fuentes(ficha['hallazgos']), strict=True):
        _exigir((fuente.empresa_id, fuente.ejecucion_id, fuente.version_id) ==
                (piloto.empresa_id, piloto.ejecucion_id, piloto.version_id))
        for campo, valor in datos.items():
            actual = getattr(fuente, campo)
            _exigir(actual == valor.strip() or (campo == 'identificador' and actual.startswith('doi:')
                                                and actual == valor.strip().lower()))
        identidad &= fuente.verificacion in ('pending', 'verified')
    hallazgos = tuple(Hallazgo(**dict(h, fuente=Fuente(**h['fuente']))) for h in ficha['hallazgos'])
    atomo = Atomo(ficha['candidata'], ficha['original'], ficha['texto'], ficha['autonoma'], hallazgos)
    admitida = proyectar(atomo, 'hipotesis')
    return bool(identidad and admitida and verificar(admitida, ficha['propuesta'])
                and claim.texto == atomo.texto and claim.certeza == 'hipotesis'
                and claim.procedencia == 'bibliografica'
                and all(c in ('no_aplica', 'verificada') for c in
                        (claim.revision_estructural, claim.revision_mecanistica)))


def _filas(piloto, rev, run):
    ops = set(Operacion.objects.select_for_update().filter(version_id=piloto.version_id)
              .values_list('pk', 'empresa_id'))
    claims = {a.pk: a for a in run.aseveraciones.select_for_update()}
    decisiones = {}
    for d in rev.dictamenes.select_for_update().order_by('pk'):
        _exigir(d.empresa_id == piloto.empresa_id and d.aseveracion_id in claims)
        decisiones[d.aseveracion_id] = d
    filas = []
    for cierre in piloto.operaciones.select_for_update().order_by('pk'):
        _exigir(cierre.empresa_id == piloto.empresa_id)
        ops.remove((cierre.operacion_id, piloto.empresa_id))
        for ficha in cierre.atomos:
            a = claims.pop(ficha['aseveracion_id'])
            _exigir(a.empresa_id == piloto.empresa_id and a.operacion_id == cierre.operacion_id)
            d = decisiones.get(a.pk)
            _exigir(not d or d.texto == a.texto)
            version = _version([rev.pk, ficha, d.pk if d else None, a.texto, a.verificacion,
                                a.revision_bibliografica, a.revision_estructural, a.revision_mecanistica])
            filas.append(dict(ficha, texto_auditado=ficha['texto'], texto=a.texto, version=version,
                              aseveracion=a, decision=d, estado=d.estado if d else D.Estado.PENDIENTE,
                              admisible=_admisible(a, ficha, piloto)))
    _exigir(not ops and not claims)
    return {'filas': filas, 'version': _version([f['version'] for f in filas])}


@_closed
@transaction.atomic
def leer(usuario, revision_id):
    return _filas(*_contexto(usuario, revision_id, [R.Estado.EN_COLA, R.Estado.EN_REVISION]))


def _fila(usuario, revision_id, aseveracion_id, version, motivo):
    _exigir(motivo.strip())
    contexto = _contexto(usuario, revision_id, [R.Estado.EN_REVISION])
    fila = next(f for f in _filas(*contexto)['filas'] if f['aseveracion_id'] == aseveracion_id)
    _exigir(fila['version'] == version)
    return contexto[1], fila


def _registrar(usuario, rev, a, estado, motivo):
    D(empresa_id=rev.empresa_id, revision=rev, aseveracion=a, texto=a.texto, estado=estado,
      motivo=motivo.strip(), revisor=usuario).save(_servicio=m._PUBLICACION)


@_closed
@transaction.atomic
def decidir(usuario, revision_id, aseveracion_id, version, estado, motivo, *,
            bibliografica=False, cientifica=False):
    rev, fila = _fila(usuario, revision_id, aseveracion_id, version, motivo)
    a = fila['aseveracion']
    if estado == D.Estado.APROBADA:
        _exigir(fila['admisible'] and bibliografica is True and cientifica is True)
        a.revision_bibliografica = 'verificada'
        a.save(update_fields=['revision_bibliografica'], _servicio=m._PUBLICACION)
    else:
        _exigir(estado == D.Estado.EXCLUIDA)
    _registrar(usuario, rev, a, estado, motivo)


@_closed
@transaction.atomic
def editar(usuario, revision_id, aseveracion_id, version, texto, motivo):
    rev, fila = _fila(usuario, revision_id, aseveracion_id, version, motivo)
    a = fila['aseveracion']
    _exigir(texto.strip() and texto != a.texto)
    m.EdicionAseveracion.objects.create(empresa_id=rev.empresa_id, aseveracion=a, revisor=usuario,
                                       texto_anterior=a.texto, texto_nuevo=texto, motivo=motivo.strip())
    a.texto = texto
    a.revision_bibliografica = 'pendiente'
    a.save(update_fields=['texto', 'revision_bibliografica'], _servicio=m._PUBLICACION)
    _registrar(usuario, rev, a, D.Estado.PENDIENTE, motivo)


@_closed
@transaction.atomic
def publicar(usuario, revision_id, version):
    piloto, rev, run = _contexto(usuario, revision_id, [R.Estado.EN_REVISION])
    datos = _filas(piloto, rev, run)
    _exigir(version == datos['version'])
    snapshot = []
    for f in datos['filas']:
        _exigir(f['decision'] and f['decision'].motivo.strip())
        if f['estado'] != D.Estado.EXCLUIDA:
            _exigir(f['estado'] == D.Estado.APROBADA and f['admisible']
                    and f['aseveracion'].revision_bibliografica == 'verificada')
            snapshot.append(f['propuesta'])
    _exigir(snapshot)
    pub = m.PublicacionPiloto(empresa_id=rev.empresa_id, piloto=piloto, revision=rev,
                              numero=piloto.publicaciones.count() + 1, snapshot=snapshot)
    pub.save(_servicio=m._PUBLICACION)
    rev.transition_to(R.Estado.PUBLICADA)
    rev.revisor = usuario
    rev.fecha_decision = timezone.now()
    rev.save(update_fields=['revisor', 'fecha_decision'], _servicio=m._PUBLICACION)
    return pub


@_closed
@transaction.atomic
def corregir(usuario, revision_id):
    piloto, rev, run = _contexto(usuario, revision_id, [R.Estado.PUBLICADA])
    pub = piloto.publicaciones.select_for_update().latest('numero')
    _exigir(pub.revision_id == rev.pk and pub.empresa_id == rev.empresa_id)
    _filas(piloto, rev, run)
    nueva = R(empresa_id=rev.empresa_id, ejecucion=run, estado=R.Estado.EN_REVISION)
    nueva.save(_servicio=m._PUBLICACION)
    return nueva
