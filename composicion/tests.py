"""Behavior tests for composition calculations and tenant isolation."""

from datetime import date
from decimal import Decimal
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from cuentas.managers import TenantManager
from cuentas.models import Empresa
from informes.models import Aseveracion, EjecucionAnalisis, RevisionInforme
from ontologia.models import Compuesto, TransformacionCompuesto, VersionOntologia
from productos.models import Ingrediente, Operacion, Producto, Version

from .models import ResultadoComposicion
from .pipeline import calcular_composicion

Usuario = get_user_model()


class ComposicionTestCase(TestCase):
    def setUp(self):
        self.empresa_a = Empresa.objects.create(nombre="Empresa Alfa")
        self.empresa_b = Empresa.objects.create(nombre="Empresa Beta")
        self.user_a = Usuario.objects.create_user(
            username="alfa-composicion",
            password="secreto-1",
            empresa=self.empresa_a,
        )
        self.user_b = Usuario.objects.create_user(
            username="beta-composicion",
            password="secreto-2",
            empresa=self.empresa_b,
        )
        self.producto_a = Producto.objects.create(
            nombre="Producto A",
            categoria="alimento",
            objetivo="venta",
            empresa=self.empresa_a,
        )
        self.producto_b = Producto.objects.create(
            nombre="Producto B",
            categoria="alimento",
            objetivo="venta",
            empresa=self.empresa_b,
        )
        self.version_a = Version.objects.create(
            numero=1,
            estado=Version.Estado.CONGELADA,
            fecha=date.today(),
            producto=self.producto_a,
            empresa=self.empresa_a,
        )
        self.version_b = Version.objects.create(
            numero=1,
            estado=Version.Estado.CONGELADA,
            fecha=date.today(),
            producto=self.producto_b,
            empresa=self.empresa_b,
        )
        self.compuesto = Compuesto.objects.create(nombre="Quercetina")
        self.destino = Compuesto.objects.create(nombre="Derivado de quercetina")
        self.ingrediente = Ingrediente.objects.create(
            nombre=self.compuesto.nombre,
            cantidad=Decimal("100"),
            unidad="mg",
            version=self.version_a,
            empresa=self.empresa_a,
        )
        self.operacion = Operacion.objects.create(
            tipo="Horneado",
            orden=1,
            version=self.version_a,
            empresa=self.empresa_a,
        )

    def crear_transformacion(self, factor, **overrides):
        values = {
            "tipo": TransformacionCompuesto.Tipo.TRANSFORMA,
            "condiciones": "Horneado a 150 °C",
            "compuesto_origen": self.compuesto,
            "compuesto_destino": self.destino,
            "factor_retencion": factor,
        }
        values.update(overrides)
        return TransformacionCompuesto.objects.create(**values)


class CalculoComposicionTests(ComposicionTestCase):
    def test_composition_requires_ingredient_quantities(self):
        self.ingrediente.cantidad = None
        self.ingrediente.save(update_fields=["cantidad"])

        with self.assertRaisesRegex(ValueError, "cantidad"):
            calcular_composicion(self.version_a)

        self.assertFalse(EjecucionAnalisis.objects.exists())
        self.assertFalse(ResultadoComposicion.objects.exists())

    def test_known_factor_produces_calculated_amount_and_assertion(self):
        self.crear_transformacion(Decimal("0.8"))
        research = mock.Mock()

        calcular_composicion(self.version_a, research=research)

        resultado = ResultadoComposicion.objects.get()
        self.assertEqual(resultado.compuesto, self.destino)
        self.assertEqual(resultado.cantidad_estimada, Decimal("80"))
        self.assertEqual(resultado.unidad, "mg")
        self.assertEqual(resultado.procedencia, "calculada")
        self.assertEqual(resultado.certeza, Aseveracion.Certeza.CONFIRMADA)
        self.assertEqual(resultado.supuestos, "")
        aseveracion = Aseveracion.objects.get()
        self.assertEqual(aseveracion.procedencia, "calculada")
        self.assertEqual(aseveracion.certeza, Aseveracion.Certeza.CONFIRMADA)
        self.assertIn("Derivado de quercetina", aseveracion.texto)
        research.assert_not_called()

    def test_unknown_transformation_records_an_estimated_assumption(self):
        supuesto = "Se supone retención completa por falta de datos del proceso."

        calcular_composicion(self.version_a, research=lambda _question: supuesto)

        resultado = ResultadoComposicion.objects.get()
        self.assertEqual(resultado.compuesto, self.compuesto)
        self.assertEqual(resultado.cantidad_estimada, Decimal("100"))
        self.assertEqual(resultado.procedencia, "estimada")
        self.assertEqual(resultado.certeza, Aseveracion.Certeza.PROBABLE)
        self.assertIn(supuesto, resultado.supuestos)
        aseveracion = Aseveracion.objects.get()
        self.assertEqual(aseveracion.procedencia, "estimada")
        self.assertEqual(aseveracion.certeza, Aseveracion.Certeza.PROBABLE)

    def test_estimated_input_caps_later_calculated_result_below_confirmed(self):
        Operacion.objects.create(
            tipo="Secado",
            orden=2,
            version=self.version_a,
            empresa=self.empresa_a,
        )
        self.crear_transformacion(
            Decimal("0.5"),
            condiciones="Secado suave",
            compuesto_destino=None,
        )

        calcular_composicion(self.version_a)

        resultado = ResultadoComposicion.objects.get()
        self.assertEqual(resultado.cantidad_estimada, Decimal("50"))
        self.assertEqual(resultado.procedencia, "calculada")
        self.assertEqual(resultado.certeza, Aseveracion.Certeza.PROBABLE)
        self.assertNotEqual(resultado.certeza, Aseveracion.Certeza.CONFIRMADA)
        self.assertIn("Horneado", resultado.supuestos)
        self.assertEqual(
            Aseveracion.objects.get().certeza, Aseveracion.Certeza.PROBABLE
        )

    def test_execution_completes_with_one_assertion_and_queued_review(self):
        revision = calcular_composicion(self.version_a)

        ejecucion = EjecucionAnalisis.objects.get()
        self.assertEqual(ejecucion.tipo, EjecucionAnalisis.Tipo.COMPOSICION)
        self.assertEqual(ejecucion.estado, EjecucionAnalisis.Estado.COMPLETADA)
        self.assertEqual(ejecucion.version, self.version_a)
        self.assertEqual(ejecucion.empresa, self.empresa_a)
        self.assertEqual(ejecucion.resultados_composicion.count(), 1)
        self.assertEqual(ejecucion.aseveraciones.count(), 1)
        self.assertEqual(revision.ejecucion, ejecucion)
        self.assertEqual(revision.empresa, self.empresa_a)
        self.assertEqual(revision.estado, RevisionInforme.Estado.EN_COLA)

    def test_execution_records_active_ontology_version(self):
        ontology_version = VersionOntologia.objects.create(
            numero=3,
            estado=VersionOntologia.Estado.ACTIVA,
            cambios="Composition ontology.",
        )

        revision = calcular_composicion(self.version_a)

        self.assertEqual(revision.ejecucion.version_ontologia, ontology_version)

    def test_research_failure_marks_execution_failed_with_cause(self):
        def failing_research(_question):
            raise RuntimeError("servicio de investigación no disponible")

        with self.assertRaisesRegex(RuntimeError, "no disponible"):
            calcular_composicion(self.version_a, research=failing_research)

        ejecucion = EjecucionAnalisis.objects.get()
        self.assertEqual(ejecucion.estado, EjecucionAnalisis.Estado.FALLIDA)
        self.assertIn("RuntimeError", ejecucion.detalle_fallo)
        self.assertIn("no disponible", ejecucion.detalle_fallo)
        self.assertFalse(ejecucion.revisiones.exists())
        self.assertFalse(ResultadoComposicion.objects.exists())
        self.assertFalse(Aseveracion.objects.exists())


class ComposicionTenantTests(ComposicionTestCase):
    def test_company_b_cannot_read_or_change_company_a_results(self):
        calcular_composicion(self.version_a)
        resultado = ResultadoComposicion.objects.get()

        self.assertIsInstance(ResultadoComposicion.objects, TenantManager)
        self.assertFalse(ResultadoComposicion._meta.get_field("empresa").null)
        with self.assertRaises(ResultadoComposicion.DoesNotExist):
            ResultadoComposicion.objects.for_user(self.user_b).get(pk=resultado.pk)
        updated = ResultadoComposicion.objects.for_user(self.user_b).filter(
            pk=resultado.pk
        ).update(supuestos="Cambio no autorizado")
        self.assertEqual(updated, 0)
        resultado.refresh_from_db()
        self.assertNotEqual(resultado.supuestos, "Cambio no autorizado")

    def test_result_rejects_execution_and_version_from_another_company(self):
        ejecucion_a = EjecucionAnalisis.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            tipo=EjecucionAnalisis.Tipo.COMPOSICION,
        )
        ejecucion_b = EjecucionAnalisis.objects.create(
            empresa=self.empresa_b,
            version=self.version_b,
            tipo=EjecucionAnalisis.Tipo.COMPOSICION,
        )
        base = {
            "empresa": self.empresa_a,
            "ejecucion": ejecucion_a,
            "version": self.version_a,
            "compuesto": self.compuesto,
            "procedencia": "calculada",
            "certeza": "confirmada",
        }

        for parent, values in (
            ("ejecucion", {**base, "ejecucion": ejecucion_b}),
            ("version", {**base, "version": self.version_b}),
        ):
            with self.subTest(parent=parent):
                with self.assertRaisesRegex(ValueError, parent):
                    ResultadoComposicion.objects.create(**values)


class ComponerCommandTests(ComposicionTestCase):
    def test_command_runs_latest_frozen_version_and_prints_summary(self):
        output = StringIO()

        call_command(
            "componer",
            self.producto_a.pk,
            empresa=self.empresa_a.nombre,
            stdout=output,
        )

        ejecucion = EjecucionAnalisis.objects.get()
        revision = ejecucion.revisiones.get()
        summary = output.getvalue()
        self.assertEqual(ejecucion.version, self.version_a)
        self.assertIn(f"Ejecución {ejecucion.pk}", summary)
        self.assertIn("completada", summary)
        self.assertIn("Resultados: 1", summary)
        self.assertIn("Aseveraciones: 1", summary)
        self.assertIn(f"Revisión: {revision.pk} (en_cola)", summary)
