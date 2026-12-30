"""Lectura de copias publicadas y acciones privadas de revisión."""

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from productos.models import Version
from . import publicacion
from .models import RevisionInforme
from .privacidad import PilotBlocked


def es_piloto(run):
    if hasattr(run, 'piloto'):
        return True
    # Una revisión desvinculada no debe habilitar la ruta clásica.
    if (run.revisiones.filter(publicacion__isnull=False).exists()
            or run.revisiones.filter(dictamenes__isnull=False).exists()):
        raise Http404
    return False


def copias(run):
    """Nunca reconstruir una publicación desde las aseveraciones actuales."""
    piloto = run.piloto
    empresa = run.empresa_id
    if (piloto.version_id != run.version_id or piloto.empresa_id != empresa
            or run.version.empresa_id != empresa or run.version.producto.empresa_id != empresa
            or run.version.estado != Version.Estado.CONGELADA or run.tipo != 'diagnostico'):
        raise Http404
    historial = []
    for rev in run.revisiones.select_related('publicacion').order_by('pk'):
        pub = getattr(rev, 'publicacion', None)
        if rev.empresa_id != empresa or bool(pub) != (rev.estado == RevisionInforme.Estado.PUBLICADA):
            raise Http404
        if pub:
            if (run.estado != 'completada' or pub.piloto_id != piloto.pk or pub.empresa_id != empresa
                    or pub.numero != len(historial) + 1 or not rev.fecha_decision
                    or not isinstance(pub.snapshot, list) or not pub.snapshot
                    or not all(isinstance(s, str) and s.strip() for s in pub.snapshot)):
                raise Http404
            historial.append(pub)
    if piloto.publicaciones.count() != len(historial):
        raise Http404
    return historial[::-1]


def detalle(request, revision):
    run = revision.ejecucion
    historial = copias(run)
    contexto = {'revision': revision, 'piloto': True, 'copias': historial}
    if revision.estado == RevisionInforme.Estado.PUBLICADA:
        contexto['copia'] = next((p for p in historial if p.revision_id == revision.pk), None)
        if not contexto['copia']:
            raise Http404
        contexto['corregible'] = run.revisiones.latest('pk') == revision
    else:
        try:
            contexto.update(publicacion.leer(request.user, revision.pk))
        except PilotBlocked:
            raise Http404 from None
    return render(request, 'informes/review_detail.html', contexto)


def actuar(request, pk, accion):
    revision = get_object_or_404(RevisionInforme, pk=pk)
    if not es_piloto(revision.ejecucion):
        raise Http404
    copias(revision.ejecucion)
    datos = request.POST
    args = request.user, pk
    version = datos.get('version', '')
    try:
        if accion == 'corregir':
            pk = publicacion.corregir(*args).pk
        elif accion == 'publicar':
            publicacion.publicar(*args, version)
        elif accion in ('editar', 'aprobar', 'excluir'):
            fila = (*args, int(datos.get('aseveracion', '')), version)
            motivo = datos.get('motivo', '')
            if accion == 'editar':
                publicacion.editar(*fila, datos.get('texto', ''), motivo)
            else:
                estado = 'aprobada' if accion == 'aprobar' else 'excluida'
                publicacion.decidir(*fila, estado, motivo,
                                    bibliografica=datos.get('bibliografica') == 'on',
                                    cientifica=datos.get('cientifica') == 'on')
        else:
            raise Http404
    except (PilotBlocked, ValueError):
        return HttpResponse('No se guardó la acción. Vuelve a cargar la revisión y comprueba las '
                            'decisiones pendientes, los motivos y las confirmaciones.', status=409,
                            content_type='text/plain; charset=utf-8')
    messages.success(request, 'Revisión actualizada.')
    return redirect('review_detail', pk=pk)
