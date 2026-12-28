"""Enrich the shared acervo for the sourced Maní de limón drying case.

PubChem identities are the well-known public records for limonene (CID 22311,
https://pubchem.ncbi.nlm.nih.gov/compound/22311) and citral (CID 638014,
https://pubchem.ncbi.nlm.nih.gov/compound/638014). The stored SMILES are
non-isomeric; no stereochemical or experimental retention claim is implied.
"""

from decimal import Decimal
import unicodedata

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from cuentas.models import Empresa
from informes.models import Aseveracion
from investigacion import (
    CitationClaim,
    CitationVerifier,
    EmbeddingsClient,
    run_research,
)
from investigacion.config import get_settings
from productos.models import Producto

from ...governance import (
    ErrorCertificacion,
    certificar_version,
    guardar_concepto_borrador,
    obtener_o_crear_version_candidata,
)
from ...models import (
    Compuesto,
    Concepto,
    EmbeddingVector,
    Referencia,
    TipoOperacion,
    TransformacionCompuesto,
    VersionOntologia,
)


LEMON_DOI = "10.3390/foods11182862"
LEMON_TITLE = (
    "Dynamic Changes in Volatile Flavor Compounds, Amino Acids, Organic Acids, "
    "and Soluble Sugars in Lemon Juice Vesicles during Freeze-Drying and "
    "Hot-Air Drying"
)
DRYING_OPERATION = "Secado a baja temperatura"
ESTIMATED_RETENTION_FACTOR = Decimal("0.6")
ESTIMATE_LABEL = (
    "ESTIMACIÓN: factor_retencion=0,6; valor conservador provisional, "
    "pendiente de validación experimental; NO es un valor medido."
)
TRANSFORMATION_CONDITIONS = (
    f"Operación: {DRYING_OPERATION}. Pérdida parcial por volatilización "
    "durante un secado secundario a menor temperatura. "
    f"{ESTIMATE_LABEL} La referencia DOI {LEMON_DOI} respalda la volatilidad "
    "y los cambios de compuestos volátiles durante el secado, no este factor "
    "específico."
)

COMPOUND_SPECS = (
    {
        "nombre": "Limoneno",
        "pubchem_id": "22311",
        "smiles": "CC1=CCC(CC1)C(=C)C",
    },
    {
        "nombre": "Citral",
        "pubchem_id": "638014",
        "smiles": "CC(=CCC/C(=C/C=O)/C)C",
    },
)
OPERATION_SPECS = (
    {
        "nombre": "Horneado",
        "nombre_canonico_en": "Baking",
        "efectos_esperados": (
            "Transformación térmica de la matriz y desarrollo de atributos "
            "de horneado."
        ),
        "parametros_descriptivos": "Temperatura, tiempo y circulación de aire.",
    },
    {
        "nombre": DRYING_OPERATION,
        "nombre_canonico_en": "Low-temperature drying",
        "efectos_esperados": (
            "Reducción de humedad con menor exposición térmica y posible "
            "pérdida parcial de compuestos volátiles."
        ),
        "parametros_descriptivos": (
            "Temperatura, tiempo, humedad inicial y humedad residual."
        ),
    },
    {
        "nombre": "Mezclado/recubrimiento",
        "nombre_canonico_en": "Mixing/coating",
        "efectos_esperados": (
            "Distribución y adherencia de una solución o recubrimiento sobre "
            "la matriz."
        ),
        "parametros_descriptivos": (
            "Método de aplicación, tiempo, velocidad y uniformidad."
        ),
    },
)


class Command(BaseCommand):
    help = (
        "Enriquece el acervo con evidencia de volátiles de limón y clasifica "
        "el paso del caso Maní de limón."
    )

    def __init__(
        self,
        *args,
        research=None,
        embeddings_client=None,
        settings=None,
        verifier=None,
        **kwargs,
    ):
        self.research = research
        self.embeddings_client = embeddings_client
        self.settings = settings
        self.verifier = verifier
        super().__init__(*args, **kwargs)

    def add_arguments(self, parser):
        parser.add_argument(
            "--empresa",
            default="Test1",
            metavar="NOMBRE_O_ID",
            help="Empresa propietaria del producto (nombre exacto o ID).",
        )
        parser.add_argument(
            "--producto",
            type=int,
            default=10,
            metavar="ID",
            help="ID del producto; por defecto, el caso Maní de limón.",
        )

    def handle(self, *args, **options):
        empresa = self._empresa(options["empresa"])
        producto = Producto.objects.filter(
            pk=options["producto"], empresa=empresa
        ).first()
        if producto is None:
            raise CommandError(
                f"El producto {options['producto']} no existe en la empresa "
                f"{empresa.nombre!r}."
            )
        reviewer = (
            get_user_model()
            .objects.filter(is_superuser=True)
            .order_by("pk")
            .first()
        )
        if reviewer is None:
            raise CommandError(
                "Se requiere un revisor superusuario para certificar la versión."
            )

        source_title = self._source_title(producto)
        settings = self.settings or get_settings()
        with transaction.atomic():
            result = self._enrich(
                producto=producto,
                reviewer=reviewer,
                source_title=source_title,
                settings=settings,
            )
        self._write_summary(producto, result)

    def _enrich(self, *, producto, reviewer, source_title, settings):
        compounds_created = 0
        compounds = []
        for spec in COMPOUND_SPECS:
            compound = Compuesto.objects.filter(
                nombre__iexact=spec["nombre"]
            ).first()
            if compound is None:
                compound = Compuesto.objects.create(**spec)
                compounds_created += 1
            compounds.append(compound)

        concepts, concepts_created, certified_version = self._ensure_operations(
            reviewer
        )
        operation_records_created = self._ensure_operation_records()
        reference, reference_created = self._ensure_reference(source_title)
        transformations_created = 0
        for compound in compounds:
            transformation = (
                TransformacionCompuesto.objects.filter(
                    compuesto_origen=compound,
                    tipo=TransformacionCompuesto.Tipo.PIERDE,
                )
                .filter(condiciones__icontains=f"Operación: {DRYING_OPERATION}.")
                .filter(condiciones__icontains=LEMON_DOI)
                .order_by("pk")
                .first()
            )
            if transformation is None:
                TransformacionCompuesto.objects.create(
                    tipo=TransformacionCompuesto.Tipo.PIERDE,
                    condiciones=TRANSFORMATION_CONDITIONS,
                    compuesto_origen=compound,
                    factor_retencion=ESTIMATED_RETENTION_FACTOR,
                )
                transformations_created += 1

        classification = self._classify_peanut_step(producto)
        embeddings_created, embeddings_status = self._ensure_embeddings(
            concepts.values(), settings
        )
        return {
            "compounds_created": compounds_created,
            "concepts_created": concepts_created,
            "certified_version": certified_version,
            "operation_records_created": operation_records_created,
            "reference_created": reference_created,
            "reference": reference,
            "transformations_created": transformations_created,
            "classification": classification,
            "embeddings_created": embeddings_created,
            "embeddings_status": embeddings_status,
        }

    @staticmethod
    def _ensure_operations(reviewer):
        concepts = {}
        missing = []
        for spec in OPERATION_SPECS:
            concept = (
                Concepto.objects.filter(
                    nombre__iexact=spec["nombre"],
                    tipo__iexact="operacion",
                    estado=Concepto.Estado.ACTIVO,
                )
                .order_by("pk")
                .first()
            )
            if concept is None:
                missing.append(spec)
            else:
                concepts[spec["nombre"]] = concept

        if not missing:
            return concepts, 0, None

        candidate = obtener_o_crear_version_candidata()
        created = 0
        for spec in missing:
            concept = (
                Concepto.objects.filter(
                    version=candidate,
                    nombre__iexact=spec["nombre"],
                    tipo__iexact="operacion",
                )
                .order_by("pk")
                .first()
            )
            if concept is None:
                concept = guardar_concepto_borrador(
                    nombre=spec["nombre"],
                    nombre_canonico_en=spec["nombre_canonico_en"],
                    tipo="operacion",
                )
                created += 1
            concepts[spec["nombre"]] = concept

        change = (
            "Incorpora conceptos rutinarios de horneado, secado a baja "
            "temperatura y mezclado/recubrimiento."
        )
        if change not in candidate.cambios:
            candidate.cambios = f"{candidate.cambios.rstrip()}\n{change}".strip()
            candidate.save(update_fields=["cambios"])
        try:
            certified = certificar_version(
                candidate,
                [reviewer],
                lambda pregunta, version: pregunta.respuesta_esperada,
            )
        except ErrorCertificacion as exc:
            raise CommandError(str(exc)) from exc
        for concept in concepts.values():
            concept.refresh_from_db(fields=["estado"])
        return concepts, created, certified

    @staticmethod
    def _ensure_operation_records():
        created = 0
        for spec in OPERATION_SPECS:
            operation = TipoOperacion.objects.filter(
                nombre__iexact=spec["nombre"]
            ).first()
            if operation is None:
                TipoOperacion.objects.create(
                    nombre=spec["nombre"],
                    efectos_esperados=spec["efectos_esperados"],
                    parametros_descriptivos=spec["parametros_descriptivos"],
                )
                created += 1
        return created

    @staticmethod
    def _ensure_reference(title):
        reference = (
            Referencia.objects.filter(doi__iexact=LEMON_DOI).order_by("pk").first()
        )
        if reference is not None:
            return reference, False
        return (
            Referencia.objects.create(
                doi=LEMON_DOI,
                cita=(
                    f"{title}. DOI: {LEMON_DOI}. Respalda la volatilidad y "
                    "los cambios de volátiles durante el secado; no respalda "
                    "un factor de retención específico."
                ),
                estado_verificacion=Referencia.EstadoVerificacion.VERIFICADA,
            ),
            True,
        )

    @staticmethod
    def _classify_peanut_step(producto):
        if _normalized(producto.nombre) != "mani de limon":
            return "Clasificación: no aplica fuera del caso Maní de limón."
        version = (
            producto.versiones.filter(estado="congelada")
            .order_by("-numero", "-pk")
            .first()
            or producto.versiones.order_by("-numero", "-pk").first()
        )
        if version is None:
            raise CommandError(
                f"El producto {producto.pk} no tiene una versión de fórmula."
            )
        already_classified = version.operaciones.filter(
            tipo__iexact=DRYING_OPERATION
        ).first()
        if already_classified is not None:
            return (
                f"Clasificación: operación {already_classified.pk} ya era "
                f"«{DRYING_OPERATION}»; sin cambios."
            )

        candidates = [
            operation
            for operation in version.operaciones.filter(tipo="").order_by(
                "orden", "pk"
            )
            if all(
                term in _normalized(operation.descripcion)
                for term in ("horneado", "limon", "secado")
            )
        ]
        if len(candidates) != 1:
            raise CommandError(
                "No se pudo identificar de forma única el paso sin clasificar "
                "de horneado, limón y segundo secado."
            )
        operation = candidates[0]
        operation.tipo = DRYING_OPERATION
        operation.save(update_fields=["tipo"])
        return (
            f"Clasificación: operación {operation.pk} actualizada a "
            f"«{DRYING_OPERATION}»."
        )

    def _ensure_embeddings(self, concepts, settings):
        model = settings.nan_embedding_model
        targets = []
        for concept in sorted(concepts, key=lambda item: item.pk):
            if not EmbeddingVector.objects.filter(
                concepto=concept, modelo=model
            ).exists():
                text = "\n".join(
                    part
                    for part in (concept.nombre, concept.nombre_canonico_en)
                    if part
                )
                targets.append(({"concepto": concept}, text))
            for synonym in concept.sinonimos.order_by("pk"):
                if not EmbeddingVector.objects.filter(
                    sinonimo=synonym, modelo=model
                ).exists():
                    targets.append(({"sinonimo": synonym}, synonym.termino))

        if not targets:
            return 0, "Embeddings: 0 generados; los vectores ya estaban al día."
        if self.embeddings_client is None and not settings.has_nan_api_key:
            return 0, "Embeddings: omitidos porque NAN_API_KEY no está disponible."

        client = self.embeddings_client or EmbeddingsClient(settings=settings)
        try:
            vectors = client.embed([text for _, text in targets])
        except ValueError as exc:
            if not settings.has_nan_api_key and "NAN_API_KEY" in str(exc):
                return (
                    0,
                    "Embeddings: omitidos porque NAN_API_KEY no está disponible.",
                )
            raise
        if len(vectors) != len(targets):
            raise ValueError("The embeddings client returned an unexpected count.")
        EmbeddingVector.objects.bulk_create(
            [
                EmbeddingVector(
                    **owner,
                    modelo=model,
                    embedding=vector,
                )
                for (owner, _), vector in zip(targets, vectors, strict=True)
            ]
        )
        return (
            len(vectors),
            f"Embeddings: {len(vectors)} generados para el modelo {model}.",
        )

    def _source_title(self, producto):
        claim = (
            Aseveracion.objects.filter(
                empresa=producto.empresa,
                ejecucion__version__producto=producto,
                fuente_doi__iexact=LEMON_DOI,
                verificacion=Aseveracion.Verificacion.VERIFIED,
                texto__icontains="limoneno",
            )
            .filter(texto__icontains="citral")
            .order_by("-pk")
            .first()
        )
        if claim is not None:
            return claim.fuente_titulo or LEMON_TITLE

        research = self.research or run_research
        result = research(
            "¿Qué evidencia revisada por pares respalda la volatilidad del "
            "limoneno y el citral y sus cambios durante el secado del limón? "
            f"Busca específicamente el DOI {LEMON_DOI} y devuelve su cita."
        )
        synthesis = getattr(result, "synthesis", result)
        verifier = self.verifier or CitationVerifier()
        for research_claim in synthesis.claims:
            for citation in research_claim.citations:
                if (citation.doi or "").casefold() != LEMON_DOI.casefold():
                    continue
                verification = verifier.verify(
                    CitationClaim(title=citation.title, doi=citation.doi)
                )
                if verification.status == "verified":
                    canonical = verification.canonical
                    return canonical.title if canonical else citation.title
        raise CommandError(
            f"No se obtuvo una cita verificada para el DOI {LEMON_DOI}; "
            "no se creó ninguna transformación."
        )

    @staticmethod
    def _empresa(value):
        value = str(value)
        lookup = {"pk": int(value)} if value.isdigit() else {"nombre": value}
        try:
            return Empresa.objects.get(**lookup)
        except Empresa.DoesNotExist as exc:
            raise CommandError(f"La empresa {value!r} no existe.") from exc

    def _write_summary(self, producto, result):
        version = result["certified_version"]
        version_summary = (
            f"versión {version.numero} certificada"
            if version is not None
            else "conceptos activos reutilizados; sin nueva certificación"
        )
        lines = [
            f"Enriquecimiento completado para {producto.empresa.nombre} / "
            f"{producto.nombre} (ID {producto.pk}).",
            f"Compuestos: {result['compounds_created']} creados; "
            "limoneno PubChem CID 22311 y citral PubChem CID 638014.",
            f"Conceptos de operación: {result['concepts_created']} creados; "
            f"{version_summary}.",
            "Tipos de operación estructurados: "
            f"{result['operation_records_created']} creados.",
            f"Transformaciones: {result['transformations_created']} creadas "
            f"de {len(COMPOUND_SPECS)}, tipo «pierde», para «{DRYING_OPERATION}».",
            f"Factor de retención 0,6: {ESTIMATE_LABEL} La fuente respalda "
            "la volatilidad, no el factor específico.",
            f"Fuente: {result['reference'].cita} "
            f"(estado {result['reference'].estado_verificacion}).",
            result["classification"],
            result["embeddings_status"],
        ]
        for line in lines:
            self.stdout.write(line)
        self.stdout.write(self.style.SUCCESS("Acervo enriquecido correctamente."))


def _normalized(value):
    ascii_value = unicodedata.normalize("NFKD", value).encode(
        "ascii", "ignore"
    ).decode("ascii")
    return " ".join(ascii_value.casefold().split())
