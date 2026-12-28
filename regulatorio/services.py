"""INVIMA process advisor service (plan §3.12).

The advisor is orientation, not legal advice: every screen that renders its
result must show ``ORIENTACION``. Formal review and signing before the INVIMA
remain with DatosCol's allied regulatory specialists (plan §3.7).

The category -> route mapping lives only in this module, in ``_RUTAS`` and
``_CATEGORIAS``. It is a documented, conservative orientation mapping pending
validation by DatosCol; it never invents additional requirements.

``NormaAplicable`` does not carry a source field of its own in the ontology.
A norm is therefore presented as applicable only when a verified
``Referencia`` in the acervo explicitly names it; otherwise the norm is
returned in ``requisitos_pendientes`` with state ``pendiente`` and is never
listed as applicable.
"""

import unicodedata

from atributos.models import AtributoCandidato, Declaracion
from ontologia.models import NormaAplicable, Referencia

ORIENTACION = (
    "orientación pendiente de validación por DatosCol; no es asesoría legal"
)

REMISION_ALIADOS = (
    "La revisión y la firma formal ante el INVIMA se remiten a los "
    "especialistas regulatorios aliados de DatosCol. El expediente del "
    "producto queda listo para esa revisión con los requisitos aplicables "
    "y los pendientes ya reunidos."
)

#: Orientation routes. The step names are shared with
#: ``PASO_POR_VIA_EVIDENCIA`` so each pending candidate points to a real stage.
_RUTAS = {
    "registro_sanitario": {
        "via": "Registro sanitario",
        "descripcion": (
            "Ruta orientativa para alimentos o bebidas procesados de mayor "
            "riesgo sanitario."
        ),
        "pasos": (
            {
                "nombre": "Preparación del expediente",
                "descripcion": (
                    "Reúne la información técnica y legal del producto antes "
                    "de radicar."
                ),
                "documentos": (
                    "Ficha técnica del producto",
                    "Fórmula cuantitativa y proceso de elaboración",
                    "Especificaciones y métodos de análisis",
                    "Etiqueta proyectada",
                    "Certificado de existencia y representación legal",
                    "Certificado de buenas prácticas de manufactura cuando aplique",
                ),
            },
            {
                "nombre": "Radicación ante INVIMA",
                "descripcion": "Presenta la solicitud con el expediente completo.",
                "documentos": (
                    "Formulario oficial de solicitud",
                    "Comprobante de pago de tarifa",
                    "Expediente técnico completo",
                ),
            },
            {
                "nombre": "Evaluación técnica y regulatoria",
                "descripcion": (
                    "Atiende la revisión de documentos, etiqueta y soportes "
                    "técnicos."
                ),
                "documentos": (
                    "Respuesta a requerimientos",
                    "Estudios de laboratorio o soportes técnicos",
                    "Soportes de atributos y declaraciones",
                ),
            },
            {
                "nombre": "Decisión, seguimiento y firma formal",
                "descripcion": (
                    "Cierra el trámite, revisa vigencias y deja la firma "
                    "formal en manos de los especialistas aliados."
                ),
                "documentos": (
                    "Resolución o acto administrativo",
                    "Registro sanitario otorgado",
                    "Seguimiento de vigencias y renovaciones",
                ),
            },
        ),
    },
    "notificacion_sanitaria": {
        "via": "Notificación sanitaria",
        "descripcion": (
            "Ruta orientativa para alimentos o bebidas procesados de menor "
            "riesgo sanitario."
        ),
        "pasos": (
            {
                "nombre": "Preparación del expediente",
                "descripcion": (
                    "Reúne la ficha técnica, la clasificación y la etiqueta "
                    "del producto."
                ),
                "documentos": (
                    "Ficha técnica del producto",
                    "Clasificación del alimento o bebida y nivel de riesgo",
                    "Fórmula cuantitativa",
                    "Etiqueta proyectada",
                ),
            },
            {
                "nombre": "Radicación ante INVIMA",
                "descripcion": "Presenta la notificación con los soportes del producto.",
                "documentos": (
                    "Formulario de notificación sanitaria",
                    "Certificado de existencia y representación legal",
                    "Comprobante de pago de tarifa",
                ),
            },
            {
                "nombre": "Evaluación técnica y regulatoria",
                "descripcion": (
                    "Aporta los soportes que respaldan el producto y sus "
                    "declaraciones."
                ),
                "documentos": (
                    "Soportes de verificación de etiqueta y producto",
                    "Estudios o soportes técnicos cuando apliquen",
                ),
            },
            {
                "nombre": "Decisión, seguimiento y firma formal",
                "descripcion": (
                    "Recibe la respuesta, controla vigencias y remite la firma "
                    "formal a los especialistas aliados."
                ),
                "documentos": (
                    "Número de notificación sanitaria",
                    "Control de etiquetas y vigencias",
                ),
            },
        ),
    },
    "permiso_sanitario": {
        "via": "Permiso sanitario",
        "descripcion": (
            "Ruta orientativa para productos primarios, importados o sujetos "
            "a permiso sanitario."
        ),
        "pasos": (
            {
                "nombre": "Preparación del expediente",
                "descripcion": (
                    "Reúne la información del producto, su origen y su etiqueta."
                ),
                "documentos": (
                    "Ficha técnica del producto",
                    "Clasificación y país de origen",
                    "Certificado sanitario de origen",
                    "Etiqueta proyectada",
                ),
            },
            {
                "nombre": "Radicación ante INVIMA",
                "descripcion": "Presenta la solicitud de permiso sanitario.",
                "documentos": (
                    "Solicitud de permiso sanitario",
                    "Certificado de origen",
                    "Factura o documento comercial",
                    "Comprobante de pago de tarifa",
                ),
            },
            {
                "nombre": "Evaluación técnica y regulatoria",
                "descripcion": (
                    "Atiende la revisión documental y la inspección cuando aplique."
                ),
                "documentos": (
                    "Revisión documental e inspección cuando aplique",
                    "Soportes técnicos y de laboratorio",
                ),
            },
            {
                "nombre": "Decisión, seguimiento y firma formal",
                "descripcion": (
                    "Cierra el permiso, revisa su vigencia y remite la firma "
                    "formal a los especialistas aliados."
                ),
                "documentos": (
                    "Permiso sanitario emitido",
                    "Seguimiento de vigencia y condiciones de comercialización",
                ),
            },
        ),
    },
}

#: Ordered keyword rules from product category to route and risk level.
_CATEGORIAS = (
    {
        "palabras": (
            "alcohol",
            "cerveza",
            "vino",
            "licor",
            "aguardiente",
            "ron",
            "energizante",
        ),
        "via": "registro_sanitario",
        "nivel_riesgo": "Alto",
    },
    {
        "palabras": (
            "lacteo",
            "leche",
            "queso",
            "yogur",
            "mantequilla",
            "carne",
            "carnico",
            "embutido",
            "pollo",
            "pescado",
            "infantil",
            "bebe",
            "suplemento",
            "dietetico",
        ),
        "via": "registro_sanitario",
        "nivel_riesgo": "Alto",
    },
    {
        "palabras": (
            "primario",
            "prima",
            "minimamente procesado",
            "importado",
            "importada",
            "exportacion",
            "granel",
            "fresco",
        ),
        "via": "permiso_sanitario",
        "nivel_riesgo": "Medio",
    },
    {
        "palabras": (
            "bebida",
            "bebidas",
            "jugo",
            "nectar",
            "agua",
            "te",
            "infusion",
            "cafe",
            "gaseosa",
        ),
        "via": "notificacion_sanitaria",
        "nivel_riesgo": "Bajo",
    },
)

_DEFAULT_VIA = "notificacion_sanitaria"
_DEFAULT_RIESGO = "Bajo"

#: Stage that unblocks each evidence path of a candidate.
PASO_POR_VIA_EVIDENCIA = {
    AtributoCandidato.ViaEvidencia.COMPOSICION: "Preparación del expediente",
    AtributoCandidato.ViaEvidencia.CRIBADO: "Evaluación técnica y regulatoria",
    AtributoCandidato.ViaEvidencia.LABORATORIO: "Evaluación técnica y regulatoria",
    AtributoCandidato.ViaEvidencia.NORMATIVA: "Decisión, seguimiento y firma formal",
}

PASO_DECLARACION = "Evaluación técnica y regulatoria"


def _normalized(text):
    """Lowercase, accent-free text for conservative matching."""
    decomposed = unicodedata.normalize("NFKD", (text or "").strip().casefold())
    return "".join(
        character for character in decomposed if not unicodedata.combining(character)
    )


def _categoria_regla(categoria):
    """Return the category route rule, falling back to a conservative default."""
    texto = _normalized(categoria)
    for regla in _CATEGORIAS:
        if any(_normalized(palabra) in texto for palabra in regla["palabras"]):
            return regla
    return {"via": _DEFAULT_VIA, "nivel_riesgo": _DEFAULT_RIESGO}


def _ruta_tramite(producto):
    """Build the documented orientation route for the product category."""
    regla = _categoria_regla(producto.categoria)
    base = _RUTAS[regla["via"]]
    pasos = [
        {
            "numero": numero,
            "nombre": paso["nombre"],
            "descripcion": paso["descripcion"],
            "documentos": list(paso["documentos"]),
        }
        for numero, paso in enumerate(base["pasos"], start=1)
    ]
    return {
        "categoria": producto.categoria,
        "via": base["via"],
        "via_codigo": regla["via"],
        "nivel_riesgo": regla["nivel_riesgo"],
        "descripcion": base["descripcion"],
        "nota": (
            "La vía se infiere de la categoría declarada del producto y debe "
            "ser validada por DatosCol."
        ),
        "pasos": pasos,
        "normas_base": [],
    }


def _texto_coincide(condicion, texto):
    """Whether a norm condition names the product or declaration category."""
    condition = _normalized(condicion)
    candidate = _normalized(texto)
    if len(candidate) < 3:
        return False
    if candidate in condition:
        return True
    if candidate.endswith("es") and len(candidate) > 4:
        stem = candidate[:-2]
    elif candidate.endswith("s") and len(candidate) > 3:
        stem = candidate[:-1]
    else:
        stem = candidate
    return len(stem) >= 3 and stem in condition


def _referencia_menciona_norma(referencia, norma):
    """Whether a reference explicitly identifies the norm by name."""
    nombre = _normalized(norma.norma)
    if not nombre:
        return False
    campos = " ".join(
        filter(
            None,
            (
                referencia.identificador_oficial,
                referencia.edicion,
                referencia.cita,
            ),
        )
    )
    if nombre in _normalized(campos):
        return True
    identificador = _normalized(referencia.identificador_oficial)
    return len(identificador) >= 4 and identificador in nombre


def _fuente_verificada(norma, referencias_verificadas):
    """Return the first verified reference that supports the norm, if any."""
    for referencia in referencias_verificadas:
        if _referencia_menciona_norma(referencia, norma):
            return referencia
    return None


def _fuente_texto(referencia):
    """Human-readable source line for a verified reference."""
    partes = []
    if referencia.identificador_oficial:
        partes.append(referencia.identificador_oficial)
    elif referencia.doi:
        partes.append(f"DOI {referencia.doi}")
    elif referencia.pmid:
        partes.append(f"PMID {referencia.pmid}")
    if referencia.edicion:
        partes.append(f"Edición {referencia.edicion}")
    if referencia.cita:
        partes.append(referencia.cita)
    return " · ".join(partes) or "Fuente verificada en el acervo"


def _requisito(norma, referencia):
    """Serialize one norm, marking whether a verified source supports it."""
    base = {
        "norma": norma.norma,
        "articulo": norma.articulo,
        "condicion": norma.condicion,
        "umbral": norma.umbral,
        "tarifa": norma.tarifa,
        "vigencia": "No registrada en el acervo",
    }
    if referencia is None:
        base.update(
            {
                "estado": "pendiente",
                "fuente": "",
                "motivo": (
                    "Sin fuente verificada en el acervo; no se presenta como "
                    "requisito aplicable."
                ),
            }
        )
    else:
        base.update(
            {
                "estado": "aplicable",
                "fuente": _fuente_texto(referencia),
                "motivo": "",
            }
        )
    return base


def _version_actual(producto):
    """The product's latest version, or None when it has no version."""
    return producto.versiones.order_by("-numero", "-pk").first()


def _pendientes_por_candidato(candidatos, declaraciones_por_candidato):
    """Summarize pending evidence and the blocking process stage per candidate."""
    pendientes = []
    for candidato in candidatos:
        declaraciones = declaraciones_por_candidato.get(candidato.pk, [])
        paso = PASO_POR_VIA_EVIDENCIA.get(
            candidato.via_evidencia, "Preparación del expediente"
        )
        pendientes.append(
            {
                "candidato_id": candidato.pk,
                "nombre": candidato.nombre,
                "via_evidencia": candidato.get_via_evidencia_display(),
                "estado": candidato.get_estado_display(),
                "soportes_pendientes": (
                    candidato.soportes_pendientes.strip()
                    or "Sin pendientes registrados."
                ),
                "paso_que_destraba": paso,
                "declaraciones": [
                    {
                        "texto": declaracion.texto,
                        "categoria": declaracion.categoria,
                        "via_regulatoria": declaracion.via_regulatoria,
                        "pendientes": (
                            declaracion.pendientes.strip()
                            or "Sin pendientes registrados."
                        ),
                        "paso_que_destraba": PASO_DECLARACION,
                        "norma": (
                            declaracion.norma.norma
                            if declaracion.norma is not None
                            else ""
                        ),
                        "articulo": (
                            declaracion.norma.articulo
                            if declaracion.norma is not None
                            else ""
                        ),
                    }
                    for declaracion in declaraciones
                ],
            }
        )
    return pendientes


def ruta_regulatoria(producto):
    """Return the tenant-safe INVIMA orientation route for one product.

    The result contains the documented category route, the applicable
    ``NormaAplicable`` records with a verified source, the unverified norms
    marked ``pendiente``, the pending evidence per candidate/declaration and
    the referral message to DatosCol's allied specialists.
    """
    version = _version_actual(producto)
    candidatos = []
    declaraciones = []
    if version is not None:
        candidatos = list(
            AtributoCandidato.objects.filter(
                empresa_id=producto.empresa_id, version_id=version.pk
            ).order_by("pk")
        )
        declaraciones = list(
            Declaracion.objects.filter(
                empresa_id=producto.empresa_id, candidato__in=candidatos
            )
            .select_related("norma")
            .order_by("pk")
        )

    declaraciones_por_candidato = {candidato.pk: [] for candidato in candidatos}
    for declaracion in declaraciones:
        declaraciones_por_candidato.setdefault(
            declaracion.candidato_id, []
        ).append(declaracion)

    normas_enlazadas = {
        declaracion.norma_id
        for declaracion in declaraciones
        if declaracion.norma_id is not None
    }
    textos_categoria = [producto.categoria] + [
        declaracion.categoria for declaracion in declaraciones
    ]
    referencias_verificadas = list(
        Referencia.objects.filter(
            estado_verificacion=Referencia.EstadoVerificacion.VERIFICADA
        ).order_by("pk")
    )

    requisitos_aplicables = []
    requisitos_pendientes = []
    for norma in NormaAplicable.objects.order_by("pk"):
        relevante = norma.pk in normas_enlazadas or any(
            _texto_coincide(norma.condicion, texto)
            for texto in textos_categoria
        )
        if not relevante:
            continue
        referencia = _fuente_verificada(norma, referencias_verificadas)
        item = _requisito(norma, referencia)
        if referencia is None:
            requisitos_pendientes.append(item)
        else:
            requisitos_aplicables.append(item)

    ruta = _ruta_tramite(producto)
    ruta["normas_base"] = [
        f"{item['norma']}, {item['articulo']}"
        for item in requisitos_aplicables
    ]

    return {
        "producto": producto,
        "orientacion": ORIENTACION,
        "ruta": ruta,
        "requisitos_aplicables": requisitos_aplicables,
        "requisitos_pendientes": requisitos_pendientes,
        "pendientes": _pendientes_por_candidato(
            candidatos, declaraciones_por_candidato
        ),
        "remision": {
            "titulo": "Remisión a especialistas regulatorios aliados",
            "mensaje": REMISION_ALIADOS,
            "expediente_listo": True,
        },
    }
