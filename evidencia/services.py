"""HTML and PDF rendering for approved distributor evidence sheets."""

from django.template.loader import render_to_string
from django.utils import timezone
from weasyprint import HTML

from informes.models import Aseveracion

PROVENANCE_TEXT = {
    Aseveracion.Procedencia.DECLARADA: "Contenido declarado por la empresa.",
    Aseveracion.Procedencia.BIBLIOGRAFICA: (
        "Contenido estimado a partir de bibliografía."
    ),
    Aseveracion.Procedencia.CALCULADA: (
        "Contenido calculado a partir de los datos registrados."
    ),
    Aseveracion.Procedencia.ESTIMADA: (
        "Contenido estimado a partir de la información disponible."
    ),
    Aseveracion.Procedencia.MEDIDA: "Contenido medido en el lote analizado.",
}

CERTAINTY_TEXT = {
    Aseveracion.Certeza.CONFIRMADA: "confirmada",
    Aseveracion.Certeza.PROBABLE: "probable",
    Aseveracion.Certeza.PLAUSIBLE: "plausible",
    Aseveracion.Certeza.HIPOTESIS: "hipótesis",
}


def _applicable_conditions(assertion):
    """Return the conditions that qualify an assertion's interpretation."""
    conditions = []
    if assertion.procedencia != Aseveracion.Procedencia.MEDIDA:
        conditions.append("Análisis del lote pendiente.")
    if assertion.operacion and assertion.operacion.datos_aproximados:
        conditions.append("Etapa aproximada.")
    if assertion.verificacion == Aseveracion.Verificacion.PENDING:
        conditions.append("Verificación de la fuente pendiente.")
    elif assertion.verificacion == Aseveracion.Verificacion.MISMATCH:
        conditions.append("La fuente disponible no respalda plenamente la afirmación.")
    if not conditions:
        conditions.append("Sin condiciones adicionales registradas.")
    return " ".join(conditions)


def _claim_blocks(ficha):
    """Build only the linked revision's non-discarded, inseparable claim blocks."""
    assertions = (
        ficha.revision.ejecucion.aseveraciones.filter(ejecucion__piloto__isnull=True)
        .exclude(certeza=Aseveracion.Certeza.DESCARTADA)
        .select_related("operacion")
        .order_by("pk")
    )
    return [
        {
            "texto": assertion.texto,
            "procedencia": PROVENANCE_TEXT[assertion.procedencia],
            "certeza": CERTAINTY_TEXT[assertion.certeza],
            "condiciones": _applicable_conditions(assertion),
        }
        for assertion in assertions
    ]


def render_ficha_html(ficha, *, fecha_emision=None):
    """Render the fixed template; branding can only change the primary color."""
    ejecucion = ficha.revision.ejecucion
    version = ejecucion.version
    return render_to_string(
        "evidencia/ficha_pdf.html",
        {
            "ficha": ficha,
            "revision": ficha.revision,
            "version": version,
            "producto": version.producto,
            "version_ontologia": ejecucion.version_ontologia,
            "claims": _claim_blocks(ficha),
            "fecha_emision": fecha_emision or timezone.localdate(),
        },
    )


def render_ficha_pdf(ficha):
    """Render a self-contained PDF without network-loaded assets."""
    return HTML(string=render_ficha_html(ficha)).write_pdf()
