"""Behavior tests for research-backed improvement options."""

from decimal import Decimal
from io import StringIO
from unittest import mock

from django.core.management import call_command

from cuentas.managers import TenantManager
from informes.models import Aseveracion, EjecucionAnalisis, RevisionInforme
from informes.tests import InformesFixtureTestCase
from investigacion import ResearchClaim, ResearchResult
from ontologia.models import VersionOntologia

from .models import OpcionMejora
from .pipeline import generar_mejoras


def improvement(
    descripcion="Ajustar la mezcla",
    beneficio_esperado="Reduce pérdidas durante el proceso",
    riesgo="Riesgo controlado",
    como_comprobaria="Medir rendimiento antes y después",
):
    return {
        "descripcion": descripcion,
        "beneficio_esperado": beneficio_esperado,
        "riesgo": riesgo,
        "como_comprobaria": como_comprobaria,
    }


class MejorasTestCase(InformesFixtureTestCase):
    def publicar_diagnostico(self):
        ejecucion = self.create_execution(
            tipo=EjecucionAnalisis.Tipo.DIAGNOSTICO,
            estado=EjecucionAnalisis.Estado.COMPLETADA,
        )
        return RevisionInforme.objects.create(
            **self.revision_kwargs(
                ejecucion, estado=RevisionInforme.Estado.PUBLICADA
            )
        )


class GenerarMejorasTests(MejorasTestCase):
    def test_improvements_require_a_published_diagnosis(self):
        research = mock.Mock(return_value=[improvement()])

        with self.assertRaisesRegex(ValueError, "diagnóstico.*publicado"):
            generar_mejoras(self.version_a, research=research)

        research.assert_not_called()
        self.assertFalse(EjecucionAnalisis.objects.exists())
        self.assertFalse(OpcionMejora.objects.exists())
        self.assertFalse(RevisionInforme.objects.exists())

    def test_options_store_all_fields_and_server_calculated_relevance(self):
        self.publicar_diagnostico()
        questions = []

        def fake_research(question):
            questions.append(question)
            return [improvement()]

        generar_mejoras(self.version_a, research=fake_research)

        opcion = OpcionMejora.objects.get()
        self.assertEqual(opcion.empresa, self.empresa_a)
        self.assertEqual(opcion.version, self.version_a)
        self.assertEqual(opcion.descripcion, "Ajustar la mezcla")
        self.assertEqual(
            opcion.beneficio_esperado, "Reduce pérdidas durante el proceso"
        )
        self.assertEqual(opcion.riesgo, "Riesgo controlado")
        self.assertEqual(
            opcion.como_comprobaria, "Medir rendimiento antes y después"
        )
        # 5 benefit words + 5 verification words - 2 risk words = 0.80.
        self.assertEqual(opcion.relevancia, Decimal("0.80"))
        self.assertEqual(opcion.estado, OpcionMejora.Estado.PROPUESTA)
        self.assertEqual(opcion.ejecucion.tipo, EjecucionAnalisis.Tipo.MEJORAS)
        self.assertEqual(len(questions), 1)
        for private_text in (self.empresa_a.nombre, self.producto_a.nombre, "Mezclado"):
            self.assertNotIn(private_text, questions[0])

    def test_ranking_orders_options_by_the_documented_rule(self):
        self.publicar_diagnostico()
        options = [
            improvement(
                descripcion="Baja",
                beneficio_esperado="Uno dos",
                riesgo="Uno dos tres cuatro cinco seis siete ocho nueve diez once",
                como_comprobaria="Medir",
            ),
            improvement(
                descripcion="Alta",
                beneficio_esperado="Uno dos tres cuatro cinco seis siete ocho",
                riesgo="Uno",
                como_comprobaria="Uno dos tres cuatro cinco seis siete ocho",
            ),
            improvement(
                descripcion="Media",
                beneficio_esperado="Uno dos tres cuatro",
                riesgo="Uno dos",
                como_comprobaria="Uno dos tres cuatro",
            ),
        ]

        generar_mejoras(self.version_a, research=lambda _question: options)

        self.assertEqual(
            list(OpcionMejora.objects.values_list("descripcion", flat=True)),
            ["Alta", "Media", "Baja"],
        )
        self.assertEqual(
            list(OpcionMejora.objects.values_list("relevancia", flat=True)),
            [Decimal("1.50"), Decimal("0.60"), Decimal("-0.70")],
        )

    def test_success_creates_one_assertion_per_option_and_a_queued_review(self):
        self.publicar_diagnostico()

        revision = generar_mejoras(
            self.version_a,
            research=lambda _question: [
                improvement(descripcion="Primera"),
                improvement(descripcion="Segunda"),
            ],
        )

        ejecucion = revision.ejecucion
        self.assertEqual(ejecucion.estado, EjecucionAnalisis.Estado.COMPLETADA)
        self.assertEqual(ejecucion.opciones_mejora.count(), 2)
        self.assertEqual(ejecucion.aseveraciones.count(), 2)
        for aseveracion in ejecucion.aseveraciones.all():
            self.assertEqual(
                aseveracion.procedencia, Aseveracion.Procedencia.ESTIMADA
            )
            self.assertEqual(aseveracion.certeza, Aseveracion.Certeza.PLAUSIBLE)
        self.assertEqual(revision.estado, RevisionInforme.Estado.EN_COLA)
        self.assertEqual(revision.empresa, self.empresa_a)

    def test_execution_records_active_ontology_version(self):
        self.publicar_diagnostico()
        ontology_version = VersionOntologia.objects.create(
            numero=4,
            estado=VersionOntologia.Estado.ACTIVA,
            cambios="Improvements ontology.",
        )

        revision = generar_mejoras(
            self.version_a, research=lambda _question: [improvement()]
        )

        self.assertEqual(revision.ejecucion.version_ontologia, ontology_version)

    def test_research_failure_marks_execution_failed_with_cause(self):
        self.publicar_diagnostico()

        def failing_research(_question):
            raise RuntimeError("servicio de investigación no disponible")

        with self.assertRaisesRegex(RuntimeError, "no disponible"):
            generar_mejoras(self.version_a, research=failing_research)

        ejecucion = EjecucionAnalisis.objects.get(
            tipo=EjecucionAnalisis.Tipo.MEJORAS
        )
        self.assertEqual(ejecucion.estado, EjecucionAnalisis.Estado.FALLIDA)
        self.assertIn("RuntimeError", ejecucion.detalle_fallo)
        self.assertIn("no disponible", ejecucion.detalle_fallo)
        self.assertFalse(ejecucion.revisiones.exists())
        self.assertFalse(ejecucion.opciones_mejora.exists())
        self.assertFalse(ejecucion.aseveraciones.exists())


class MejorasTenantTests(MejorasTestCase):
    def test_company_b_cannot_read_or_change_company_a_options(self):
        self.publicar_diagnostico()
        generar_mejoras(
            self.version_a, research=lambda _question: [improvement()]
        )
        opcion = OpcionMejora.objects.get()

        self.assertIsInstance(OpcionMejora.objects, TenantManager)
        self.assertFalse(OpcionMejora._meta.get_field("empresa").null)
        with self.assertRaises(OpcionMejora.DoesNotExist):
            OpcionMejora.objects.for_user(self.user_b).get(pk=opcion.pk)
        updated = OpcionMejora.objects.for_user(self.user_b).filter(
            pk=opcion.pk
        ).update(descripcion="Cambio no autorizado")
        self.assertEqual(updated, 0)
        opcion.refresh_from_db()
        self.assertEqual(opcion.descripcion, "Ajustar la mezcla")

    def test_option_rejects_version_and_execution_from_another_company(self):
        ejecucion_a = self.create_execution(
            tipo=EjecucionAnalisis.Tipo.MEJORAS
        )
        ejecucion_b = self.create_execution(
            empresa=self.empresa_b,
            version=self.version_b,
            tipo=EjecucionAnalisis.Tipo.MEJORAS,
        )
        base = {
            "empresa": self.empresa_a,
            "version": self.version_a,
            "ejecucion": ejecucion_a,
            "relevancia": Decimal("1"),
            **improvement(),
        }

        for parent, values in (
            ("version", {**base, "version": self.version_b}),
            ("ejecucion", {**base, "ejecucion": ejecucion_b}),
        ):
            with self.subTest(parent=parent):
                with self.assertRaisesRegex(ValueError, parent):
                    OpcionMejora.objects.create(**values)


class MejorarCommandTests(MejorasTestCase):
    def test_command_runs_service_and_prints_summary_without_live_research(self):
        self.publicar_diagnostico()
        result = ResearchResult(
            summary="Opciones generales",
            claims=[
                ResearchClaim(
                    text=(
                        "descripcion: Ajustar la mezcla\n"
                        "beneficio_esperado: Reduce pérdidas durante el proceso\n"
                        "riesgo: Riesgo controlado\n"
                        "como_comprobaria: Medir rendimiento antes y después"
                    )
                )
            ],
        )
        output = StringIO()

        with mock.patch(
            "composicion.pipeline.run_research", return_value=result
        ) as research:
            call_command(
                "mejorar",
                self.producto_a.pk,
                empresa=self.empresa_a.nombre,
                stdout=output,
            )

        research.assert_called_once()
        ejecucion = EjecucionAnalisis.objects.get(
            tipo=EjecucionAnalisis.Tipo.MEJORAS
        )
        summary = output.getvalue()
        self.assertIn(f"Ejecución {ejecucion.pk}", summary)
        self.assertIn("completada", summary)
        self.assertIn("Opciones: 1", summary)
        self.assertIn("Aseveraciones: 1", summary)
        self.assertIn(f"Revisión: {ejecucion.revisiones.get().pk} (en_cola)", summary)
