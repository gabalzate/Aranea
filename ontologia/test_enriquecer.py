"""Behavior tests for the sourced Maní de limón ontology enrichment."""

from datetime import date
from decimal import Decimal
from io import StringIO
from unittest.mock import Mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from composicion.pipeline import calcular_composicion
from composicion.models import ResultadoComposicion
from cuentas.models import Empresa
from informes.models import Aseveracion, EjecucionAnalisis
from investigacion import (
    AcademicResult,
    CandidateCitation,
    CitationVerification,
    ResearchClaim,
    ResearchResult,
)
from investigacion.config import Settings
from productos.models import Ingrediente, Operacion, Producto, Version

from .management.commands.enriquecer_ontologia import (
    DRYING_OPERATION,
    ESTIMATED_RETENTION_FACTOR,
    LEMON_DOI,
    PARENT_OPERATION,
    SEQUENCE_RELATION,
    Command as EnriquecerOntologiaCommand,
)
from .models import (
    EMBEDDING_VECTOR_DIMENSION,
    Compuesto,
    Concepto,
    EmbeddingVector,
    Referencia,
    Relacion,
    TipoOperacion,
    TransformacionCompuesto,
    VersionOntologia,
)


LEMON_TITLE = (
    "Dynamic Changes in Volatile Flavor Compounds, Amino Acids, Organic Acids, "
    "and Soluble Sugars in Lemon Juice Vesicles during Freeze-Drying and "
    "Hot-Air Drying"
)


class FakeEmbeddingsClient:
    def __init__(self):
        self.calls = []

    def embed(self, texts):
        self.calls.append(list(texts))
        return [
            [float(index + 1)] + [0.0] * (EMBEDDING_VECTOR_DIMENSION - 1)
            for index in range(len(texts))
        ]


class FakeVerifier:
    def verify(self, claim):
        return CitationVerification(
            status="verified",
            claim=claim,
            canonical=AcademicResult(
                title=LEMON_TITLE,
                authors=[],
                doi=LEMON_DOI,
                abstract="Drying changes volatile flavor compounds in lemon.",
                source="Crossref",
                source_url=f"https://doi.org/{LEMON_DOI}",
                retrieval_date=date(2026, 12, 23),
            ),
            detail="deterministic test verdict",
        )


class EnriquecerOntologiaTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Test1")
        self.revisor = get_user_model().objects.create_superuser(
            username="revisor-enriquecimiento",
            password="secret-test-only",
            empresa=self.empresa,
        )
        self.producto = Producto.objects.create(
            pk=10,
            nombre="Mani de limon",
            categoria="Snack",
            objetivo="Composición",
            empresa=self.empresa,
        )
        self.version = Version.objects.create(
            numero=1,
            estado=Version.Estado.CONGELADA,
            fecha=date(2026, 12, 23),
            producto=self.producto,
            empresa=self.empresa,
        )
        self.operacion = Operacion.objects.create(
            tipo="",
            descripcion=(
                "Horneado del maní, aplicación de solución de limón mediante "
                "mezclado y un segundo secado a menor temperatura."
            ),
            orden=1,
            version=self.version,
            empresa=self.empresa,
        )
        self.ejecucion = EjecucionAnalisis.objects.create(
            empresa=self.empresa,
            version=self.version,
            tipo=EjecucionAnalisis.Tipo.DIAGNOSTICO,
            estado=EjecucionAnalisis.Estado.COMPLETADA,
        )
        self.diagnosis_claim = Aseveracion.objects.create(
            empresa=self.empresa,
            ejecucion=self.ejecucion,
            operacion=self.operacion,
            texto=(
                "El limoneno y el citral son volátiles y susceptibles a "
                "degradación térmica y ácida durante el secado."
            ),
            procedencia=Aseveracion.Procedencia.BIBLIOGRAFICA,
            certeza=Aseveracion.Certeza.PROBABLE,
            fuente_doi=LEMON_DOI,
            fuente_titulo=LEMON_TITLE,
            fuente_url=f"https://doi.org/{LEMON_DOI}",
            verificacion=Aseveracion.Verificacion.VERIFIED,
        )

    def run_command(self, **kwargs):
        output = StringIO()
        command = EnriquecerOntologiaCommand(
            research=kwargs.pop("research", Mock()),
            embeddings_client=kwargs.pop("embeddings_client", FakeEmbeddingsClient()),
            settings=kwargs.pop("settings", Settings(nan_api_key="test-key")),
            **kwargs,
        )
        call_command(command, stdout=output)
        return output.getvalue()

    def test_enrichment_is_idempotent_sourced_and_classifies_the_step(self):
        research = Mock()
        embeddings = FakeEmbeddingsClient()

        first_output = self.run_command(research=research, embeddings_client=embeddings)
        first_counts = {
            "compuestos": Compuesto.objects.count(),
            "transformaciones": TransformacionCompuesto.objects.count(),
            "conceptos": Concepto.objects.count(),
            "relaciones": Relacion.objects.count(),
            "tipos": TipoOperacion.objects.count(),
            "versiones": VersionOntologia.objects.count(),
            "referencias": Referencia.objects.count(),
            "embeddings": EmbeddingVector.objects.count(),
        }
        second_output = self.run_command(research=research, embeddings_client=embeddings)

        self.assertEqual(
            first_counts,
            {
                "compuestos": 2,
                "transformaciones": 2,
                "conceptos": 4,
                "relaciones": 2,
                "tipos": 3,
                "versiones": 1,
                "referencias": 1,
                "embeddings": 4,
            },
        )
        self.assertEqual(
            first_counts,
            {
                "compuestos": Compuesto.objects.count(),
                "transformaciones": TransformacionCompuesto.objects.count(),
                "conceptos": Concepto.objects.count(),
                "relaciones": Relacion.objects.count(),
                "tipos": TipoOperacion.objects.count(),
                "versiones": VersionOntologia.objects.count(),
                "referencias": Referencia.objects.count(),
                "embeddings": EmbeddingVector.objects.count(),
            },
        )
        self.assertEqual(len(embeddings.calls), 1)
        research.assert_not_called()

        limoneno = Compuesto.objects.get(nombre__iexact="limoneno")
        citral = Compuesto.objects.get(nombre__iexact="citral")
        self.assertEqual((limoneno.pubchem_id, citral.pubchem_id), ("22311", "638014"))
        self.assertEqual(limoneno.smiles, "CC1=CCC(CC1)C(=C)C")
        self.assertEqual(citral.smiles, "CC(=CCC/C(=C/C=O)/C)C")

        transformaciones = TransformacionCompuesto.objects.order_by("compuesto_origen__nombre")
        self.assertEqual(
            {rule.compuesto_origen_id for rule in transformaciones},
            {limoneno.pk, citral.pk},
        )
        for transformacion in transformaciones:
            self.assertEqual(transformacion.tipo, TransformacionCompuesto.Tipo.PIERDE)
            self.assertEqual(transformacion.factor_retencion, ESTIMATED_RETENTION_FACTOR)
            self.assertIn(DRYING_OPERATION.casefold(), transformacion.condiciones.casefold())
            self.assertIn("ESTIMACIÓN", transformacion.condiciones)
            self.assertIn("NO es un valor medido", transformacion.condiciones)
            self.assertIn("pendiente de validación experimental", transformacion.condiciones)
            self.assertIn(LEMON_DOI, transformacion.condiciones)

        referencia = Referencia.objects.get(doi=LEMON_DOI)
        self.assertEqual(referencia.estado_verificacion, Referencia.EstadoVerificacion.VERIFICADA)
        self.assertIn(LEMON_TITLE, referencia.cita)
        self.operacion.refresh_from_db()
        self.assertEqual(self.operacion.tipo, DRYING_OPERATION)
        self.assertEqual(Concepto.objects.filter(estado=Concepto.Estado.ACTIVO).count(), 4)
        version = VersionOntologia.objects.get()
        self.assertEqual(version.estado, VersionOntologia.Estado.ACTIVA)
        self.assertEqual(list(version.revisores.all()), [self.revisor])

        for output in (first_output, second_output):
            self.assertIn("ESTIMACIÓN", output)
            self.assertIn("NO es un valor medido", output)
            self.assertIn(LEMON_DOI, output)
        self.assertIn("2 creadas", first_output)
        self.assertIn("0 creadas", second_output)

    def test_enrichment_creates_parent_hierarchy_and_process_sequence_idempotently(self):
        self.run_command()

        parent = Concepto.objects.get(
            nombre=PARENT_OPERATION, estado=Concepto.Estado.ACTIVO
        )
        self.assertEqual(parent.tipo, "operacion")
        concepts = {
            concept.nombre: concept
            for concept in Concepto.objects.filter(
                estado=Concepto.Estado.ACTIVO,
                tipo__iexact="operacion",
            )
        }
        expected_operations = (
            "Horneado",
            "Mezclado/recubrimiento",
            DRYING_OPERATION,
        )
        for name in expected_operations:
            self.assertEqual(concepts[name].padre_id, parent.pk)
        self.assertCountEqual(
            Relacion.objects.values_list(
                "concepto_origen__nombre", "concepto_destino__nombre", "tipo"
            ),
            [
                ("Horneado", "Mezclado/recubrimiento", SEQUENCE_RELATION),
                ("Mezclado/recubrimiento", DRYING_OPERATION, SEQUENCE_RELATION),
            ],
        )
        first_counts = (
            Concepto.objects.count(),
            Relacion.objects.count(),
            VersionOntologia.objects.count(),
        )
        self.run_command()
        self.assertEqual(
            first_counts,
            (
                Concepto.objects.count(),
                Relacion.objects.count(),
                VersionOntologia.objects.count(),
            ),
        )
        self.assertEqual(
            Concepto.objects.filter(estado=Concepto.Estado.ACTIVO).count(), 4
        )

    def test_enrichment_migrates_existing_active_operations_without_duplicates(self):
        active_version = VersionOntologia.objects.create(
            numero=1,
            estado=VersionOntologia.Estado.ACTIVA,
            cambios="Versión vigente previa",
        )
        for nombre in ("Horneado", "Mezclado/recubrimiento", DRYING_OPERATION):
            Concepto.objects.create(
                nombre=nombre,
                tipo="operacion",
                estado=Concepto.Estado.ACTIVO,
                version=active_version,
            )

        self.run_command()

        active_version.refresh_from_db()
        self.assertEqual(active_version.estado, VersionOntologia.Estado.RETIRADA)
        self.assertEqual(
            VersionOntologia.objects.filter(
                estado=VersionOntologia.Estado.ACTIVA
            ).count(),
            1,
        )
        active_concepts = Concepto.objects.filter(
            estado=Concepto.Estado.ACTIVO,
            tipo__iexact="operacion",
        )
        self.assertEqual(active_concepts.count(), 4)
        parent = active_concepts.get(nombre=PARENT_OPERATION)
        for nombre in ("Horneado", "Mezclado/recubrimiento", DRYING_OPERATION):
            self.assertEqual(active_concepts.get(nombre=nombre).padre_id, parent.pk)
        self.assertEqual(Relacion.objects.count(), 2)

    def test_matching_transformation_changes_composition_without_research(self):
        self.run_command()
        Ingrediente.objects.create(
            nombre="Limoneno",
            cantidad=Decimal("100.000"),
            unidad="mg",
            version=self.version,
            empresa=self.empresa,
        )

        revision = calcular_composicion(self.version, research=None)

        resultado = ResultadoComposicion.objects.get(ejecucion=revision.ejecucion)
        self.assertEqual(resultado.cantidad_estimada, Decimal("60.000000"))
        self.assertEqual(resultado.procedencia, ResultadoComposicion.Procedencia.CALCULADA)

    def test_embeddings_are_skipped_gracefully_without_a_nan_key(self):
        output = self.run_command(
            embeddings_client=None,
            settings=Settings(nan_api_key=None),
        )

        self.assertEqual(EmbeddingVector.objects.count(), 0)
        self.assertEqual(Compuesto.objects.count(), 2)
        self.assertEqual(TransformacionCompuesto.objects.count(), 2)
        self.assertIn("Embeddings: omitidos", output)
        self.assertIn("NAN_API_KEY", output)

    def test_research_fallback_uses_a_verified_matching_citation(self):
        self.diagnosis_claim.delete()
        research = Mock(
            return_value=ResearchResult(
                summary="Drying changes lemon volatiles.",
                claims=[
                    ResearchClaim(
                        text="Limonene and citral are volatile during drying.",
                        citations=[CandidateCitation(title=LEMON_TITLE, doi=LEMON_DOI)],
                    )
                ],
            )
        )

        self.run_command(research=research, verifier=FakeVerifier())

        research.assert_called_once()
        referencia = Referencia.objects.get(doi=LEMON_DOI)
        self.assertEqual(referencia.estado_verificacion, Referencia.EstadoVerificacion.VERIFICADA)
        self.assertIn(LEMON_TITLE, referencia.cita)

    def test_other_products_are_not_classified(self):
        self.producto.nombre = "Otro producto"
        self.producto.save(update_fields=["nombre"])

        output = self.run_command()

        self.operacion.refresh_from_db()
        self.assertEqual(self.operacion.tipo, "")
        self.assertIn("Clasificación: no aplica", output)
