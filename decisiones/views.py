"""Owner-facing investment decisions screens.

Every view requires a logged-in company user and resolves the product
through Producto.objects.for_user(request.user), so a URL of another
company returns 404. Decisions are registered through the existing
registrar_decision service, which creates the linked screening request or
laboratory sample when the decision type requires one.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET

from atributos.models import AtributoCandidato
from composicion.models import OpcionMejora
from cribado.models import SolicitudCribado
from productos.models import Producto
from validacion.models import Laboratorio

from .models import Decision
from .services import registrar_decision

_SIN_LABORATORIO = (
    "La decisión de ensayo requiere un laboratorio registrado. "
    "DatosCol debe registrar un laboratorio primero."
)
_SUJETO_INVALIDO = "El candidato o la opción seleccionada no pertenece a este producto."


def _producto_y_version(user, pk):
    """Return the company's product and its current version."""
    producto = get_object_or_404(Producto.objects.for_user(user), pk=pk)
    version = producto.versiones.order_by("-numero").first()
    if version is None:
        raise Http404("The product has no version.")
    return producto, version


def _parse_sujeto(value):
    """Split a prefixed subject value into its kind and identifier."""
    value = (value or "").strip()
    if not value:
        return None, None
    if ":" in value:
        prefix, _, identifier = value.partition(":")
        prefix = prefix.strip().casefold()
        if prefix in {"atributo", "candidato"}:
            return "atributo", identifier.strip()
        if prefix in {"opcion", "mejora"}:
            return "opcion", identifier.strip()
        return "invalido", identifier.strip()
    if value.isdigit():
        return None, value
    return "invalido", value


def _resolve_candidate(user, version, raw):
    """Resolve a candidate only inside this user's version/product."""
    try:
        pk = int(raw)
    except (TypeError, ValueError):
        return None, False
    candidate = (
        AtributoCandidato.objects.for_user(user)
        .filter(pk=pk, version=version)
        .first()
    )
    return candidate, candidate is not None


def _resolve_option(user, version, raw):
    """Resolve an improvement option only inside this user's version/product."""
    try:
        pk = int(raw)
    except (TypeError, ValueError):
        return None, False
    option = (
        OpcionMejora.objects.for_user(user)
        .filter(pk=pk, version=version)
        .first()
    )
    return option, option is not None


def _decision_context(request, producto, version, valores=None):
    """Build the tenant-scoped context shared by GET and failed POST."""
    candidatos = list(
        AtributoCandidato.objects.for_user(request.user)
        .filter(version=version)
        .order_by("pk")
    )
    opciones = list(
        OpcionMejora.objects.for_user(request.user)
        .filter(version=version)
        .order_by("-relevancia", "pk")
    )
    sujetos = [
        {"value": f"atributo:{candidate.pk}", "label": f"Atributo · {candidate.nombre}"}
        for candidate in candidatos
    ] + [
        {"value": f"opcion:{option.pk}", "label": f"Mejora · {option.descripcion}"}
        for option in opciones
    ]
    laboratorios = list(Laboratorio.objects.order_by("nombre"))
    decisiones = list(
        Decision.objects.for_user(request.user)
        .filter(version__producto=producto)
        .select_related(
            "version",
            "opcion_mejora",
            "atributo_candidato",
            "solicitud_cribado",
            "muestra",
        )
        .order_by("-fecha", "-pk")
    )
    return {
        "producto": producto,
        "version": version,
        "hay_opciones": bool(sujetos),
        "sujetos": sujetos,
        "laboratorios": laboratorios,
        "hay_laboratorios": bool(laboratorios),
        "tipos": Decision.Tipo.choices,
        "decisiones": decisiones,
        "valores": valores or {},
    }


def _render_page(request, producto, version, valores=None, status=None):
    response = render(
        request,
        "decisiones/decisiones_detail.html",
        _decision_context(request, producto, version, valores),
        status=status,
    )
    return response


@login_required
def decisiones_producto(request, pk):
    """List the product's decisions and register a new one on POST."""
    producto, version = _producto_y_version(request.user, pk)
    if request.method != "POST":
        return _render_page(request, producto, version)

    post = request.POST
    tipo = (post.get("tipo") or "").strip()
    regla_rango = (post.get("regla_rango") or "").strip()
    resultado = (post.get("resultado") or "").strip()
    sujeto = (post.get("sujeto") or "").strip()
    atributo_raw = (
        post.get("atributo_candidato") or post.get("candidato") or ""
    ).strip()
    opcion_raw = (
        post.get("opcion_mejora") or post.get("opcion") or ""
    ).strip()
    laboratorio_raw = (post.get("laboratorio") or "").strip()

    kind, identifier = _parse_sujeto(sujeto)
    if kind == "invalido":
        messages.error(request, _SUJETO_INVALIDO)
        return _render_page(
            request,
            producto,
            version,
            {
                "tipo": tipo,
                "regla_rango": regla_rango,
                "resultado": resultado,
                "sujeto": sujeto,
                "laboratorio": laboratorio_raw,
            },
        )
    if kind == "atributo" and not atributo_raw:
        atributo_raw = identifier
    elif kind == "opcion" and not opcion_raw:
        opcion_raw = identifier
    elif kind is None and identifier and not atributo_raw and not opcion_raw:
        candidate, _found = _resolve_candidate(request.user, version, identifier)
        if candidate is not None:
            atributo_raw = identifier
        else:
            opcion_raw = identifier

    candidate = None
    if atributo_raw:
        candidate, valid = _resolve_candidate(request.user, version, atributo_raw)
        if not valid:
            messages.error(request, _SUJETO_INVALIDO)
            return _render_page(
                request,
                producto,
                version,
                {
                    "tipo": tipo,
                    "regla_rango": regla_rango,
                    "resultado": resultado,
                    "sujeto": sujeto,
                    "laboratorio": laboratorio_raw,
                },
            )
    option = None
    if opcion_raw:
        option, valid = _resolve_option(request.user, version, opcion_raw)
        if not valid:
            messages.error(request, _SUJETO_INVALIDO)
            return _render_page(
                request,
                producto,
                version,
                {
                    "tipo": tipo,
                    "regla_rango": regla_rango,
                    "resultado": resultado,
                    "sujeto": sujeto,
                    "laboratorio": laboratorio_raw,
                },
            )

    valores = {
        "tipo": tipo,
        "regla_rango": regla_rango,
        "resultado": resultado,
        "sujeto": sujeto,
        "laboratorio": laboratorio_raw,
    }
    if tipo not in Decision.Tipo.values:
        messages.error(request, "El tipo de decisión no es válido.")
        return _render_page(request, producto, version, valores)
    if not regla_rango:
        messages.error(request, "La regla de rango es obligatoria.")
        return _render_page(request, producto, version, valores)

    laboratorio = None
    if tipo == Decision.Tipo.ENSAYO:
        if not laboratorio_raw:
            messages.error(request, _SIN_LABORATORIO)
            return _render_page(request, producto, version, valores)
        try:
            laboratorio = Laboratorio.objects.get(pk=int(laboratorio_raw))
        except (Laboratorio.DoesNotExist, TypeError, ValueError):
            messages.error(request, _SIN_LABORATORIO)
            return _render_page(request, producto, version, valores)

    try:
        registrar_decision(
            version,
            tipo,
            regla_rango,
            opcion_mejora=option,
            atributo_candidato=candidate,
            laboratorio=laboratorio,
            resultado=resultado,
        )
    except ValueError as exc:
        messages.error(request, str(exc))
        return _render_page(request, producto, version, valores)

    messages.success(request, "Decisión registrada.")
    return redirect("decisiones_producto", pk=producto.pk)


@login_required
@require_GET
def solicitud_cribado_detail(request, producto_pk, pk):
    """Show one screening request linked from the product's decisions."""
    producto = get_object_or_404(
        Producto.objects.for_user(request.user), pk=producto_pk
    )
    solicitud = get_object_or_404(
        SolicitudCribado.objects.for_user(request.user).select_related("version"),
        pk=pk,
        version__producto=producto,
    )
    return render(
        request,
        "decisiones/solicitud_cribado_detail.html",
        {"producto": producto, "solicitud": solicitud},
    )
