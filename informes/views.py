"""Tenant-scoped owner pages and superuser-only DatosCol review pages."""

from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template import RequestContext, Template
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from evidencia.models import FichaEvidencia
from productos.models import Version
from telemetria.seleccion import modelo_actual, seleccionar_modelo

from . import publicacion, vistas_piloto
from .privacidad import PilotBlocked
from .forms import (
    AssertionEditForm,
    ReturnRevisionForm,
    ReviewLayerForm,
    ReviewLayersForm,
)
from .models import Aseveracion, EdicionAseveracion, EjecucionAnalisis, RevisionInforme
from .motor import estado_motor, iniciar_motor
from .panel_consumo import ModeloForm, consumo_por_producto
from .pipeline import solicitar_diagnostico
from .seguimiento import productos_registrados, solicitudes_en_espera
from .tasks import enqueue_diagnosis


def superuser_required(view):
    """Allow DatosCol superusers; authenticated company users receive 403."""

    @wraps(view)
    def check_superuser(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return login_required(check_superuser)


@login_required
@require_POST
@transaction.atomic
def request_diagnosis(request, pk):
    """Queue one idempotent diagnosis without running research inline."""
    version = get_object_or_404(Version.objects.for_user(request.user), pk=pk)
    try:
        ejecucion = solicitar_diagnostico(version)
    except ValueError:
        messages.error(request, "Esta versión no admite una solicitud de análisis.")
        return redirect("version_detail", pk=version.producto_id)
    enqueue_diagnosis(ejecucion)
    return redirect("ejecucion_detail", pk=ejecucion.pk)


@login_required
@require_GET
def execution_detail(request, pk):
    """Show only the owner's execution and only published report content."""
    ejecucion = get_object_or_404(
        EjecucionAnalisis.objects.for_user(request.user).select_related(
            "version__producto", "version_ontologia"
        ),
        pk=pk,
    )
    if vistas_piloto.es_piloto(ejecucion):
        return render(request, "informes/execution_detail.html", {
            "ejecucion": ejecucion, "piloto": True, "copias": vistas_piloto.copias(ejecucion),
        })
    revision_publicada = (
        ejecucion.revisiones.filter(estado=RevisionInforme.Estado.PUBLICADA)
        .order_by("-fecha_decision", "-pk")
        .first()
    )
    aseveraciones = (
        ejecucion.aseveraciones.order_by("pk") if revision_publicada else ()
    )
    fichas_aprobadas = (
        FichaEvidencia.objects.for_user(request.user)
        .filter(
            estado=FichaEvidencia.Estado.APROBADA_VIGENTE,
            revision__ejecucion=ejecucion,
            revision__estado=RevisionInforme.Estado.PUBLICADA,
        )
        .order_by("pk")
    )
    return render(
        request,
        "informes/execution_detail.html",
        {
            "ejecucion": ejecucion,
            "revision_publicada": revision_publicada,
            "aseveraciones": aseveraciones,
            "fichas_aprobadas": fichas_aprobadas,
        },
    )


@superuser_required
@require_http_methods(["GET", "POST"])
def panel_consumo(request):
    form = ModeloForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        try:
            seleccionar_modelo(form.cleaned_data["modelo"] or form.cleaned_data["nuevo"])
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, "Modelo guardado para las nuevas solicitudes.")
            return redirect("panel_consumo")
    return render(request, "informes/consumo.html", {
        "form": form, "actual": modelo_actual(),
        "pagina": consumo_por_producto(request.GET.get("pagina")),
    })


@superuser_required
@require_GET
def producto_seguimiento(request):
    """Read-only cross-company overview, separate from scientific review."""
    return render(
        request,
        "informes/seguimiento_productos.html",
        {"pagina": productos_registrados(request.GET.get("pagina"))},
    )


@superuser_required
@require_GET
def motor_estado(request):
    return render(request, "informes/_motor.html", {
        "motor": estado_motor(), "desde": request.GET.get("desde"),
    })


@superuser_required
@require_POST
def motor_iniciar(request):
    if not settings.ARANEA_MOTOR_WEB:
        raise PermissionDenied
    try:
        if not iniciar_motor():
            messages.info(request, "Ya hay un trabajador o un inicio en curso.")
    except OSError:
        messages.error(request, "No se pudo iniciar el motor. Revisa el servicio e inténtalo de nuevo.")
    return redirect("review_queue" if request.POST.get("desde") == "revision" else "home")


@superuser_required
@require_GET
def review_queue(request):
    """List every company's active reviews, newest revision first."""
    revisiones = (
        RevisionInforme.objects.filter(
            estado__in=(
                RevisionInforme.Estado.EN_COLA,
                RevisionInforme.Estado.EN_REVISION,
            ),
            empresa_id=F("ejecucion__empresa_id"),
            ejecucion__empresa_id=F("ejecucion__version__empresa_id"),
            ejecucion__version__empresa_id=F("ejecucion__version__producto__empresa_id"),
        )
        .select_related("empresa", "ejecucion__version__producto")
        .order_by("-pk")
    )
    return render(
        request,
        "informes/review_queue.html",
        {
            "revisiones": revisiones,
            "solicitudes": solicitudes_en_espera(request.GET.get("pagina")),
            "motor": estado_motor(),
        },
    )


@superuser_required
@require_GET
def review_detail(request, pk):
    """Show all evidence, correction history and review layers."""
    revision = get_object_or_404(
        RevisionInforme.objects.select_related(
            "empresa", "ejecucion__version__producto", "revisor"
        ).prefetch_related("ejecucion__aseveraciones__ediciones__revisor"),
        pk=pk,
    )
    if vistas_piloto.es_piloto(revision.ejecucion):
        return vistas_piloto.detalle(request, revision)
    return render(
        request,
        "informes/review_detail.html",
        {
            "revision": revision,
            "aseveraciones": revision.ejecucion.aseveraciones.order_by("pk"),
            "capas": ("bibliografica", "estructural", "mecanistica"),
            "estados_capa": Aseveracion.Revision.choices,
        },
    )


@superuser_required
@require_POST
def revision_piloto(request, pk, accion):
    return vistas_piloto.actuar(request, pk, accion)


def _locked_revision(pk):
    revision = get_object_or_404(RevisionInforme.objects.select_for_update(), pk=pk)
    if vistas_piloto.es_piloto(revision.ejecucion):
        raise PermissionDenied
    return revision


def _revision_detail_redirect(revision):
    return redirect("review_detail", pk=revision.pk)


def _invalid_transition(request, revision):
    messages.error(request, "La transición de estado no es válida para esta revisión.")
    return _revision_detail_redirect(revision)


def _require_en_revision(request, revision):
    if revision.estado == RevisionInforme.Estado.EN_REVISION:
        return True
    messages.error(request, "La revisión debe estar en revisión para modificarla.")
    return False


def _revision_assertion(revision, assertion_pk):
    return get_object_or_404(
        Aseveracion, pk=assertion_pk, ejecucion=revision.ejecucion
    )


@superuser_required
@require_POST
@transaction.atomic
def review_start(request, pk):
    revision = get_object_or_404(RevisionInforme, pk=pk)
    if vistas_piloto.es_piloto(revision.ejecucion):
        try:
            publicacion.leer(request.user, pk)
        except PilotBlocked:
            raise PermissionDenied from None
        revision.refresh_from_db()
    else:
        revision = _locked_revision(pk)
    try:
        revision.transition_to(RevisionInforme.Estado.EN_REVISION)
    except ValueError:
        return _invalid_transition(request, revision)
    messages.success(request, "Revisión iniciada.")
    return _revision_detail_redirect(revision)


_REVIEW_LAYERS_TEMPLATE = Template(
    """{% load informes_labels %}
<div class="review-layer" id="review-layers-{{ aseveracion.pk }}">
  <form class="review-layer__batch" method="post"
        action="{% url 'review_layers' revision.pk aseveracion.pk %}"
        hx-post="{% url 'review_layers' revision.pk aseveracion.pk %}"
        hx-target="#review-layers-{{ aseveracion.pk }}"
        hx-swap="outerHTML">
    {% csrf_token %}
    <div class="review-layer__fields">
      <label>Revisión bibliográfica
        <select name="revision_bibliografica">
          {% for value, label in estados_capa %}
            <option value="{{ value }}"{% if value == aseveracion.revision_bibliografica %} selected{% endif %}>{{ value|informe_label }}</option>
          {% endfor %}
        </select>
      </label>
      <label>Revisión estructural
        <select name="revision_estructural">
          {% for value, label in estados_capa %}
            <option value="{{ value }}"{% if value == aseveracion.revision_estructural %} selected{% endif %}>{{ value|informe_label }}</option>
          {% endfor %}
        </select>
      </label>
      <label>Revisión mecanística
        <select name="revision_mecanistica">
          {% for value, label in estados_capa %}
            <option value="{{ value }}"{% if value == aseveracion.revision_mecanistica %} selected{% endif %}>{{ value|informe_label }}</option>
          {% endfor %}
        </select>
      </label>
    </div>
    <div class="review-layer__actions">
      <button type="submit">Guardar</button>
    </div>
    {% if saved %}<p class="review-layer__feedback" role="status">Capas de revisión actualizadas.</p>{% endif %}
    {% if error %}<p class="errorlist nonfield" role="alert">{{ error }}</p>{% endif %}
  </form>
</div>
"""
)


def _render_review_layers(
    request, revision, aseveracion, *, saved=False, error=""
):
    return HttpResponse(
        _REVIEW_LAYERS_TEMPLATE.render(
            RequestContext(
                request,
                {
                    "revision": revision,
                    "aseveracion": aseveracion,
                    "estados_capa": Aseveracion.Revision.choices,
                    "saved": saved,
                    "error": error,
                },
            )
        )
    )


@superuser_required
@require_POST
@transaction.atomic
def review_layers(request, pk, assertion_pk):
    revision = _locked_revision(pk)
    aseveracion = _revision_assertion(revision, assertion_pk)
    if revision.estado != RevisionInforme.Estado.EN_REVISION:
        return _render_review_layers(
            request,
            revision,
            aseveracion,
            error="La revisión debe estar en revisión para modificarla.",
        )
    form = ReviewLayersForm(request.POST)
    if not form.is_valid():
        return _render_review_layers(
            request,
            revision,
            aseveracion,
            error="Selecciona un estado de revisión válido.",
        )
    fields = (
        "revision_bibliografica",
        "revision_estructural",
        "revision_mecanistica",
    )
    for field_name in fields:
        setattr(aseveracion, field_name, form.cleaned_data[field_name])
    aseveracion.save(update_fields=list(fields))
    return _render_review_layers(
        request, revision, aseveracion, saved=True
    )


@superuser_required
@require_POST
@transaction.atomic
def review_layer(request, pk, assertion_pk):
    revision = _locked_revision(pk)
    if not _require_en_revision(request, revision):
        return _revision_detail_redirect(revision)
    aseveracion = _revision_assertion(revision, assertion_pk)
    form = ReviewLayerForm(request.POST)
    if not form.is_valid():
        messages.error(request, "La capa o el estado de revisión no son válidos.")
        return _revision_detail_redirect(revision)
    field_name = f"revision_{form.cleaned_data['capa']}"
    setattr(aseveracion, field_name, form.cleaned_data["estado"])
    aseveracion.save(update_fields=[field_name])
    messages.success(request, "Estado de la capa de revisión actualizado.")
    return _revision_detail_redirect(revision)


@superuser_required
@require_POST
@transaction.atomic
def review_assertion_edit(request, pk, assertion_pk):
    revision = _locked_revision(pk)
    if not _require_en_revision(request, revision):
        return _revision_detail_redirect(revision)
    aseveracion = _revision_assertion(revision, assertion_pk)
    form = AssertionEditForm(request.POST)
    if not form.is_valid():
        messages.error(request, "El texto y el motivo de la corrección son obligatorios.")
        return _revision_detail_redirect(revision)
    texto_anterior = aseveracion.texto
    aseveracion.texto = form.cleaned_data["texto"]
    aseveracion.save(update_fields=["texto"])
    EdicionAseveracion.objects.create(
        empresa=aseveracion.empresa,
        aseveracion=aseveracion,
        revisor=request.user,
        texto_anterior=texto_anterior,
        texto_nuevo=aseveracion.texto,
        motivo=form.cleaned_data["motivo"],
    )
    messages.success(request, "Aseveración corregida y cambio registrado.")
    return _revision_detail_redirect(revision)


@superuser_required
@require_POST
@transaction.atomic
def review_return(request, pk):
    revision = _locked_revision(pk)
    form = ReturnRevisionForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Debes indicar un motivo para devolver la revisión.")
        return _revision_detail_redirect(revision)
    try:
        revision.transition_to(RevisionInforme.Estado.DEVUELTA)
    except ValueError:
        return _invalid_transition(request, revision)
    revision.motivo = form.cleaned_data["motivo"]
    revision.save(update_fields=["motivo"])
    messages.success(request, "Revisión devuelta con el motivo indicado.")
    return _revision_detail_redirect(revision)


@superuser_required
@require_POST
@transaction.atomic
def review_publish(request, pk):
    revision = _locked_revision(pk)
    try:
        revision.transition_to(RevisionInforme.Estado.PUBLICADA)
    except ValueError:
        return _invalid_transition(request, revision)
    revision.revisor = request.user
    revision.fecha_decision = timezone.now()
    revision.save(update_fields=["revisor", "fecha_decision"])
    messages.success(request, "Informe publicado para la empresa.")
    return _revision_detail_redirect(revision)
