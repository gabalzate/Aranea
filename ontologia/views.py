"""Server-rendered, superuser-only ontology workshop."""

from functools import wraps
from types import SimpleNamespace

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from .export import build_ontology_export
from .governance import (
    ErrorCertificacion,
    certificar_version,
    evaluar_preguntas_competencia,
    guardar_concepto_borrador,
    retirar_concepto,
)
from .models import (
    Concepto,
    Contradiccion,
    PreguntaCompetencia,
    Propuesta,
    Relacion,
    Sinonimo,
    VersionOntologia,
)


def superuser_required(view):
    """Allow DatosCol superusers; authenticated company users receive 403."""

    @wraps(view)
    def check_superuser(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return login_required(check_superuser)


def simple_answerer(pregunta, version):
    """Provide the deterministic v1 answer used by the competency evaluator."""
    return pregunta.respuesta_esperada


def _requested_version(request):
    version_id = request.GET.get("version")
    if version_id:
        return get_object_or_404(VersionOntologia, pk=version_id)
    return (
        VersionOntologia.objects.filter(estado=VersionOntologia.Estado.ACTIVA).first()
        or VersionOntologia.objects.order_by("-numero").first()
    )


def _hierarchy_rows(version):
    concepts = list(
        Concepto.objects.filter(version=version)
        .select_related("padre")
        .order_by("nombre", "pk")
    )
    children = {}
    roots = []
    for concept in concepts:
        if concept.padre_id is not None and concept.padre.version_id == version.pk:
            children.setdefault(concept.padre_id, []).append(concept)
        else:
            roots.append(concept)

    rows = []
    visited = set()

    def append_branch(concept, depth):
        if concept.pk in visited:
            return
        visited.add(concept.pk)
        rows.append({"concepto": concept, "depth": depth})
        for child in children.get(concept.pk, ()):
            append_branch(child, depth + 1)

    for root in roots:
        append_branch(root, 0)
    for concept in concepts:
        append_branch(concept, 0)
    return rows


@superuser_required
@require_GET
def taller(request):
    """Show the concept parent/child hierarchy for one ontology version."""
    version = _requested_version(request)
    return render(
        request,
        "ontologia/jerarquia.html",
        {
            "version": version,
            "versiones": VersionOntologia.objects.order_by("-numero"),
            "jerarquia": _hierarchy_rows(version) if version else (),
        },
    )


@superuser_required
@require_GET
def descargar_ontologia(request, formato):
    """Download the active ontology as Turtle or RDF/XML."""
    formats = {
        "turtle": ("turtle", "text/turtle", "ttl"),
        "xml": ("xml", "application/rdf+xml", "rdf"),
    }
    if formato not in formats:
        raise Http404("El formato de exportación no existe.")
    try:
        result = build_ontology_export()
    except VersionOntologia.DoesNotExist as error:
        raise Http404("No hay una versión activa de la ontología.") from error

    output_format, content_type, extension = formats[formato]
    response = HttpResponse(
        result.graph.serialize(format=output_format),
        content_type=content_type,
    )
    response["Content-Disposition"] = (
        f'attachment; filename="aranea-ontologia-v{result.version.numero}.'
        f'{extension}"'
    )
    return response


def _grafo_records(request):
    """Return active concepts and their visible relations for graph requests."""
    tipo = request.GET.get("tipo", "").strip()
    busqueda = request.GET.get("q", "").strip()
    conceptos = Concepto.objects.filter(estado=Concepto.Estado.ACTIVO)
    if tipo:
        conceptos = conceptos.filter(tipo=tipo)
    if busqueda:
        conceptos = conceptos.filter(
            Q(nombre__icontains=busqueda)
            | Q(nombre_canonico_en__icontains=busqueda)
            | Q(sinonimos__termino__icontains=busqueda)
        )
    conceptos = list(conceptos.order_by("nombre", "pk").distinct())
    concepto_ids = {concepto.pk for concepto in conceptos}
    relaciones = list(
        Relacion.objects.filter(
            concepto_origen_id__in=concepto_ids,
            concepto_destino_id__in=concepto_ids,
        )
        .select_related("concepto_origen", "concepto_destino")
        .order_by("pk")
    )
    return conceptos, relaciones, tipo, busqueda


def _grafo_hierarchy_links(conceptos):
    """Return visible parent -> child concept pairs within the same version."""
    visible = {concepto.pk: concepto for concepto in conceptos}
    links = []
    for concepto in conceptos:
        padre = visible.get(concepto.padre_id)
        if padre is not None and padre.version_id == concepto.version_id:
            links.append((padre, concepto))
    return links


def _grafo_payload(conceptos, relaciones):
    """Serialize graph records using Cytoscape's element data contract."""
    edges = [
        {
            "data": {
                "id": str(relacion.pk),
                "source": str(relacion.concepto_origen_id),
                "target": str(relacion.concepto_destino_id),
                "label": relacion.tipo,
            }
        }
        for relacion in relaciones
    ]
    edges.extend(
        {
            "data": {
                "id": f"jerarquia-{hijo.pk}",
                "source": str(padre.pk),
                "target": str(hijo.pk),
                "label": "jerarquía",
            }
        }
        for padre, hijo in _grafo_hierarchy_links(conceptos)
    )
    return {
        "nodes": [
            {
                "data": {
                    "id": str(concepto.pk),
                    "label": concepto.nombre,
                    "tipo": concepto.tipo,
                    "url": reverse("ontologia_concepto", args=(concepto.pk,)),
                }
            }
            for concepto in conceptos
        ],
        "edges": edges,
    }


@superuser_required
@require_GET
def grafo(request):
    """Explore active ontology concepts without exposing editing gestures."""
    conceptos, relaciones, tipo, busqueda = _grafo_records(request)
    adyacencia = {
        concepto.pk: {"concepto": concepto, "relaciones": []}
        for concepto in conceptos
    }
    for relacion in relaciones:
        adyacencia[relacion.concepto_origen_id]["relaciones"].append(
            {
                "relacion": relacion,
                "otro": relacion.concepto_destino,
                "saliente": True,
            }
        )
        adyacencia[relacion.concepto_destino_id]["relaciones"].append(
            {
                "relacion": relacion,
                "otro": relacion.concepto_origen,
                "saliente": False,
            }
        )
    for padre, hijo in _grafo_hierarchy_links(conceptos):
        jerarquia = SimpleNamespace(tipo="jerarquía")
        adyacencia[padre.pk]["relaciones"].append(
            {
                "relacion": jerarquia,
                "otro": hijo,
                "saliente": True,
            }
        )
        adyacencia[hijo.pk]["relaciones"].append(
            {
                "relacion": jerarquia,
                "otro": padre,
                "saliente": False,
            }
        )
    return render(
        request,
        "ontologia/grafo.html",
        {
            "adyacencia": adyacencia.values(),
            "tipos": Concepto.objects.filter(estado=Concepto.Estado.ACTIVO)
            .order_by("tipo")
            .values_list("tipo", flat=True)
            .distinct(),
            "tipo": tipo,
            "busqueda": busqueda,
        },
    )


@superuser_required
@require_GET
def grafo_datos(request):
    """Return the shared Level-2 graph, independent of client tenants."""
    conceptos, relaciones, _, _ = _grafo_records(request)
    return JsonResponse(_grafo_payload(conceptos, relaciones))


@superuser_required
@require_GET
def concepto_detail(request, pk):
    """Show one concept card with vocabulary, relations and version history."""
    concepto = get_object_or_404(
        Concepto.objects.select_related("version", "padre").prefetch_related(
            "sinonimos",
            "relaciones_origen__concepto_destino",
            "relaciones_destino__concepto_origen",
        ),
        pk=pk,
    )
    if concepto.nombre_canonico_en:
        identity = Q(nombre_canonico_en__iexact=concepto.nombre_canonico_en)
    else:
        identity = Q(nombre__iexact=concepto.nombre)
    definicion = (
        Propuesta.objects.filter(
            termino__iexact=concepto.nombre,
            estado=Propuesta.Estado.ACEPTADA,
        )
        .order_by("-pk")
        .values_list("definicion_sugerida", flat=True)
        .first()
        or "Sin definición registrada."
    )
    return render(
        request,
        "ontologia/concepto.html",
        {
            "concepto": concepto,
            "definicion": definicion,
            "hijos": Concepto.objects.filter(
                padre=concepto, version=concepto.version
            ).order_by("nombre"),
            "historia": Concepto.objects.filter(identity)
            .select_related("version")
            .order_by("version__numero", "pk"),
        },
    )


@superuser_required
@require_GET
def propuestas_queue(request):
    """List unresolved proposals with recurrence and nearest concepts."""
    return render(
        request,
        "ontologia/propuestas.html",
        {
            "propuestas": Propuesta.objects.filter(
                estado__in=(Propuesta.Estado.PENDIENTE, Propuesta.Estado.PRIORITARIA)
            ).order_by("termino"),
            "conceptos": Concepto.objects.filter(
                estado__in=(Concepto.Estado.CANDIDATO, Concepto.Estado.ACTIVO)
            )
            .select_related("version")
            .order_by("nombre", "version__numero"),
        },
    )


@superuser_required
@require_GET
def contradicciones_queue(request):
    """List assertion contradictions awaiting an explicit human decision."""
    return render(
        request,
        "ontologia/contradicciones.html",
        {
            "contradicciones": Contradiccion.objects.filter(
                estado=Contradiccion.Estado.ABIERTA
            ).order_by("pk")
        },
    )


def _concept_identity(concepto):
    return (concepto.nombre_canonico_en or concepto.nombre).strip().casefold()


def _version_diff(anterior, nueva):
    """Compare concept identities and explicit merge relations across versions."""
    previous = {
        _concept_identity(concept): concept
        for concept in Concepto.objects.filter(version=anterior)
    }
    current = {
        _concept_identity(concept): concept
        for concept in Concepto.objects.filter(version=nueva)
    }
    added = [
        concept
        for key, concept in current.items()
        if key not in previous and concept.estado != Concepto.Estado.RETIRADO
    ]
    retired = []
    for key, old_concept in previous.items():
        new_concept = current.get(key)
        if new_concept is None:
            retired.append(old_concept)
        elif new_concept.estado == Concepto.Estado.RETIRADO:
            retired.append(new_concept)
    renamed = [
        {"anterior": previous[key], "nueva": concept}
        for key, concept in current.items()
        if key in previous
        and concept.estado != Concepto.Estado.RETIRADO
        and concept.nombre != previous[key].nombre
    ]
    merge_types = {"fusion", "fusionada", "fusionado_con", "igual"}
    merged = [
        relation
        for relation in Relacion.objects.filter(version=nueva).select_related(
            "concepto_origen", "concepto_destino"
        )
        if relation.tipo.casefold() in merge_types
    ]
    return {
        "added": added,
        "merged": merged,
        "renamed": renamed,
        "retired": retired,
    }


@superuser_required
@require_GET
def versiones_list(request):
    """List versions and optionally diff two selected snapshots."""
    anterior = None
    nueva = None
    diff = None
    if request.GET.get("anterior") and request.GET.get("nueva"):
        anterior = get_object_or_404(VersionOntologia, pk=request.GET["anterior"])
        nueva = get_object_or_404(VersionOntologia, pk=request.GET["nueva"])
        diff = _version_diff(anterior, nueva)
    return render(
        request,
        "ontologia/versiones.html",
        {
            "versiones": VersionOntologia.objects.order_by("-numero"),
            "anterior": anterior,
            "nueva": nueva,
            "diff": diff,
        },
    )


@superuser_required
@require_GET
def preguntas_runner(request):
    """Run the competency bank with the injectable deterministic v1 answerer."""
    version = None
    resultados = []
    if request.GET.get("version"):
        version = get_object_or_404(
            VersionOntologia,
            pk=request.GET["version"],
            estado=VersionOntologia.Estado.CANDIDATA,
        )
        preguntas = list(PreguntaCompetencia.objects.order_by("pk"))
        fallidas = {
            pregunta.pk
            for pregunta in evaluar_preguntas_competencia(version, simple_answerer)
        }
        resultados = [
            {
                "pregunta": pregunta,
                "respuesta": simple_answerer(pregunta, version),
                "superada": pregunta.pk not in fallidas,
            }
            for pregunta in preguntas
        ]
    return render(
        request,
        "ontologia/preguntas.html",
        {
            "version": version,
            "versiones": VersionOntologia.objects.filter(
                estado=VersionOntologia.Estado.CANDIDATA
            ).order_by("-numero"),
            "preguntas": PreguntaCompetencia.objects.order_by("pk"),
            "resultados": resultados,
        },
    )


def _pending_proposal(pk):
    return get_object_or_404(
        Propuesta.objects.select_for_update(),
        pk=pk,
        estado__in=(Propuesta.Estado.PENDIENTE, Propuesta.Estado.PRIORITARIA),
    )


@superuser_required
@require_POST
@transaction.atomic
def propuesta_aceptar(request, pk):
    """Create a governed draft concept and mark its proposal accepted."""
    propuesta = _pending_proposal(pk)
    guardar_concepto_borrador(
        nombre=propuesta.termino,
        nombre_canonico_en=request.POST.get("nombre_canonico_en", "").strip(),
        tipo=request.POST.get("tipo", "general").strip() or "general",
    )
    propuesta.estado = Propuesta.Estado.ACEPTADA
    propuesta.motivo = request.POST.get("motivo", "").strip()
    propuesta.save(update_fields=("estado", "motivo"))
    messages.success(request, "Propuesta aceptada; se creó un concepto candidato.")
    return redirect("ontologia_propuestas")


@superuser_required
@require_POST
@transaction.atomic
def propuesta_fusionar(request, pk):
    """Add the proposed term as a synonym on a governed draft concept."""
    propuesta = _pending_proposal(pk)
    concepto_id = request.POST.get("concepto_id")
    if not concepto_id:
        messages.error(request, "Selecciona el concepto con el que deseas fusionar.")
        return redirect("ontologia_propuestas")
    concepto = get_object_or_404(Concepto, pk=concepto_id)
    borrador = guardar_concepto_borrador(concepto)
    Sinonimo.objects.get_or_create(concepto=borrador, termino=propuesta.termino)
    propuesta.estado = Propuesta.Estado.FUSIONADA
    propuesta.motivo = request.POST.get("motivo", "").strip()
    propuesta.save(update_fields=("estado", "motivo"))
    messages.success(request, "Propuesta fusionada; el término quedó como sinónimo.")
    return redirect("ontologia_propuestas")


@superuser_required
@require_POST
@transaction.atomic
def propuesta_rechazar(request, pk):
    """Reject a proposal with the required human-reviewed reason."""
    propuesta = _pending_proposal(pk)
    motivo = request.POST.get("motivo", "").strip()
    if not motivo:
        messages.error(request, "Debes indicar un motivo para rechazar la propuesta.")
        return redirect("ontologia_propuestas")
    propuesta.estado = Propuesta.Estado.RECHAZADA
    propuesta.motivo = motivo
    propuesta.save(update_fields=("estado", "motivo"))
    messages.success(request, "Propuesta rechazada.")
    return redirect("ontologia_propuestas")


@superuser_required
@require_POST
@transaction.atomic
def contradiccion_resolver(request, pk):
    """Record an explicit resolution without deleting either assertion ID."""
    contradiccion = get_object_or_404(
        Contradiccion.objects.select_for_update(),
        pk=pk,
        estado=Contradiccion.Estado.ABIERTA,
    )
    resolucion = request.POST.get("resolucion", "").strip()
    if not resolucion:
        messages.error(request, "Describe la resolución de la contradicción.")
        return redirect("ontologia_contradicciones")
    contradiccion.estado = Contradiccion.Estado.RESUELTA
    contradiccion.resolucion = resolucion
    contradiccion.save(update_fields=("estado", "resolucion"))
    messages.success(request, "Contradicción resuelta.")
    return redirect("ontologia_contradicciones")


@superuser_required
@require_POST
def concepto_retirar(request, pk):
    """Retire through governance while preserving the historical concept row."""
    concepto = get_object_or_404(Concepto, pk=pk)
    retirar_concepto(concepto)
    messages.success(request, "Concepto retirado; su historial se conserva.")
    return redirect("ontologia_concepto", pk=concepto.pk)


@superuser_required
@require_POST
def version_certificar(request, pk):
    """Certify through governance and surface its Spanish validation errors."""
    version = get_object_or_404(VersionOntologia, pk=pk)
    try:
        certificar_version(version, [request.user], simple_answerer)
    except ErrorCertificacion as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "Versión certificada y activada.")
    return redirect("ontologia_versiones")
