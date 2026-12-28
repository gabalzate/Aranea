"""Behavior tests for ingredient compound content and compound results."""

from decimal import Decimal
from unittest import mock

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from cuentas.managers import TenantManager
from informes.models import Aseveracion
from ontologia.models import Compuesto, TransformacionCompuesto

from .models import ContenidoCompuesto, ResultadoComposicion
from .pipeline import calcular_composicion
from .seed import seed_peanut_lemon_estimates
from .tests import ComposicionTestCase


class ContenidoCompuestoTests(ComposicionTestCase):
    def test_content_is_tenant_scoped_and_validates_parent_and_fraction(self):
        contenido = ContenidoCompuesto.objects.create(
            empresa=self.empresa_a,
            ingrediente=self.ingrediente,
            compuesto=self.compuesto,
            fraccion=Decimal("0.25"),
            procedencia=ContenidoCompuesto.Procedencia.ESTIMADA,
            supuestos="Estimación pendiente de validación.",
        )

        self.assertIsInstance(ContenidoCompuesto.objects, TenantManager)
        self.assertFalse(ContenidoCompuesto._meta.get_field("empresa").null)
        self.assertFalse(
            ContenidoCompuesto.objects.for_user(self.user_b)
            .filter(pk=contenido.pk)
            .exists()
        )
        with self.assertRaisesRegex(ValueError, "ingrediente"):
            ContenidoCompuesto.objects.create(
                empresa=self.empresa_a,
                ingrediente=self.version_b.ingredientes.create(
                    nombre="Ingrediente B", empresa=self.empresa_b
                ),
                compuesto=self.compuesto,
                fraccion=Decimal("0.25"),
                procedencia=ContenidoCompuesto.Procedencia.DECLARADA,
            )
        contenido.fraccion = Decimal("1.01")
        with self.assertRaises(ValidationError):
            contenido.full_clean()

    def test_content_is_unique_per_ingredient_and_compound(self):
        values = {
            "empresa": self.empresa_a,
            "ingrediente": self.ingrediente,
            "compuesto": self.compuesto,
            "fraccion": Decimal("0.25"),
            "procedencia": ContenidoCompuesto.Procedencia.DECLARADA,
        }
        ContenidoCompuesto.objects.create(**values)

        with self.assertRaises(IntegrityError), transaction.atomic():
            ContenidoCompuesto.objects.create(**values)


class CompoundCompositionTests(ComposicionTestCase):
    def setUp(self):
        super().setUp()
        self.limoneno = Compuesto.objects.create(nombre="Limoneno")
        self.contenido = ContenidoCompuesto.objects.create(
            empresa=self.empresa_a,
            ingrediente=self.ingrediente,
            compuesto=self.limoneno,
            fraccion=Decimal("0.25"),
            procedencia=ContenidoCompuesto.Procedencia.ESTIMADA,
            supuestos="Fracción preliminar de prueba; no medida.",
        )

    def crear_transformacion_compuesto(self, factor):
        return TransformacionCompuesto.objects.create(
            tipo=TransformacionCompuesto.Tipo.PIERDE,
            condiciones="Horneado a 150 °C",
            compuesto_origen=self.limoneno,
            factor_retencion=factor,
        )

    def test_known_factor_calculates_quantity_fraction_times_retention(self):
        self.crear_transformacion(Decimal("0.8"))
        self.crear_transformacion_compuesto(Decimal("0.6"))
        research = mock.Mock()

        calcular_composicion(self.version_a, research=research)

        resultado = ResultadoComposicion.objects.get(compuesto=self.limoneno)
        self.assertEqual(resultado.cantidad_estimada, Decimal("15"))
        self.assertEqual(resultado.unidad, "mg")
        self.assertEqual(resultado.procedencia, "calculada")
        self.assertNotEqual(resultado.certeza, Aseveracion.Certeza.CONFIRMADA)
        self.assertEqual(resultado.certeza, Aseveracion.Certeza.PROBABLE)
        research.assert_not_called()

    def test_compound_assumptions_document_fraction_and_estimated_factor(self):
        self.crear_transformacion_compuesto(Decimal("0.6"))

        calcular_composicion(self.version_a)

        supuestos = ResultadoComposicion.objects.get(
            compuesto=self.limoneno
        ).supuestos
        self.assertIn(self.ingrediente.nombre, supuestos)
        self.assertIn("100", supuestos)
        self.assertIn("0.25", supuestos)
        self.assertIn("Fracción preliminar de prueba; no medida.", supuestos)
        self.assertIn("factor_retencion=0.6", supuestos)
        self.assertIn("ESTIMACIÓN", supuestos)
        self.assertIn("pendiente de validación", supuestos)

    def test_unknown_compound_factor_produces_an_estimate(self):
        calcular_composicion(
            self.version_a, research=lambda _question: "Retención desconocida."
        )

        resultado = ResultadoComposicion.objects.get(compuesto=self.limoneno)
        self.assertEqual(resultado.cantidad_estimada, Decimal("25"))
        self.assertEqual(resultado.procedencia, "estimada")
        self.assertEqual(resultado.certeza, Aseveracion.Certeza.PROBABLE)
        self.assertIn("Retención desconocida.", resultado.supuestos)

    def test_compound_rows_leave_ingredient_level_results_unchanged(self):
        self.crear_transformacion(Decimal("0.8"))
        fields = (
            "compuesto_id",
            "compuesto_nombre",
            "cantidad_estimada",
            "unidad",
            "procedencia",
            "certeza",
            "supuestos",
        )
        calcular_composicion(self.version_a)
        ingrediente_antes = ResultadoComposicion.objects.values(*fields).get(
            compuesto=self.destino
        )
        self.crear_transformacion_compuesto(Decimal("0.6"))

        revision = calcular_composicion(self.version_a)

        resultados = revision.ejecucion.resultados_composicion
        ingrediente_despues = resultados.values(*fields).get(
            compuesto=self.destino
        )
        self.assertEqual(ingrediente_despues, ingrediente_antes)
        self.assertEqual(resultados.count(), 2)


class PeanutEstimateSeedTests(ComposicionTestCase):
    def test_seed_is_idempotent_and_labels_both_fractions_as_estimates(self):
        Compuesto.objects.create(nombre="Limoneno")
        Compuesto.objects.create(nombre="Citral")
        self.ingrediente.nombre = "Jugo de limón"
        self.ingrediente.save(update_fields=["nombre"])

        primeros = seed_peanut_lemon_estimates(self.ingrediente)
        segundos = seed_peanut_lemon_estimates(self.ingrediente)

        self.assertEqual(ContenidoCompuesto.objects.count(), 2)
        self.assertEqual(
            [contenido.pk for contenido in primeros],
            [contenido.pk for contenido in segundos],
        )
        por_nombre = {
            contenido.compuesto.nombre: contenido
            for contenido in ContenidoCompuesto.objects.select_related("compuesto")
        }
        self.assertEqual(por_nombre["Limoneno"].fraccion, Decimal("0.0075"))
        self.assertEqual(por_nombre["Citral"].fraccion, Decimal("0.0010"))
        for contenido in por_nombre.values():
            self.assertEqual(contenido.empresa, self.empresa_a)
            self.assertEqual(
                contenido.procedencia,
                ContenidoCompuesto.Procedencia.ESTIMADA,
            )
            self.assertIn("ESTIMACIÓN ARANEA, NO MEDIDA", contenido.supuestos)
            self.assertIn("pendiente de validación", contenido.supuestos)
