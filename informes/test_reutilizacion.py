"""Tests for dependency-aware reuse in derived product versions (spec S2)."""

from datetime import date

from informes import models as informes_models
from informes.tests import InformesFixtureTestCase
from productos.models import Ingrediente, Operacion, Parametro, Version


def capturar_dependencias(*args, **kwargs):
    from informes.reutilizacion import capturar_dependencias as capture

    return capture(*args, **kwargs)


def evaluar_reutilizacion(*args, **kwargs):
    from informes.reutilizacion import evaluar_reutilizacion as evaluate

    return evaluate(*args, **kwargs)


class ReutilizacionConclusionTests(InformesFixtureTestCase):
    def setUp(self):
        super().setUp()
        self.parametro_origen = Parametro.objects.create(
            nombre="Concentración",
            unidad="%",
            valor="10",
            operacion=self.operacion_a,
            empresa=self.empresa_a,
        )
        self.ejecucion_origen = self.create_execution(
            estado=informes_models.EjecucionAnalisis.Estado.COMPLETADA
        )
        self.revision_origen = informes_models.RevisionInforme.objects.create(
            **self.revision_kwargs(
                self.ejecucion_origen,
                estado=informes_models.RevisionInforme.Estado.PUBLICADA,
            )
        )
        self.comparacion = self.create_assertion(
            self.ejecucion_origen,
            operacion=self.operacion_a,
            texto="La concentración está dentro del intervalo estudiado.",
        )

    def create_derived_version(self, concentration="10", with_parameter=True):
        version = Version.objects.create(
            numero=2,
            fecha=date.today(),
            producto=self.producto_a,
            empresa=self.empresa_a,
            version_origen=self.version_a,
        )
        operacion = Operacion.objects.create(
            tipo=self.operacion_a.tipo,
            orden=self.operacion_a.orden,
            version=version,
            empresa=self.empresa_a,
        )
        if with_parameter:
            Parametro.objects.create(
                nombre=self.parametro_origen.nombre,
                unidad=self.parametro_origen.unidad,
                valor=concentration,
                operacion=operacion,
                empresa=self.empresa_a,
            )
        return version, operacion

    def decision_for(self, decisions, assertion):
        return next(
            decision
            for decision in decisions
            if decision.aseveracion_origen_id == assertion.pk
        )

    def test_capture_records_operation_parameter_and_explicit_ingredient(self):
        ingrediente = Ingrediente.objects.create(
            nombre="Cacao",
            cantidad=5,
            unidad="g",
            version=self.version_a,
            empresa=self.empresa_a,
        )

        capturar_dependencias(self.comparacion, ingredientes=[ingrediente])

        dependencias = informes_models.DependenciaAseveracion.objects.filter(
            aseveracion=self.comparacion
        )
        self.assertEqual(dependencias.count(), 3)
        self.assertEqual(
            dependencias.get(tipo="operacion").elemento_id,
            self.operacion_a.pk,
        )
        parametro = dependencias.get(tipo="parametro")
        self.assertEqual(parametro.elemento_id, self.parametro_origen.pk)
        self.assertEqual(parametro.valor_snapshot, "10")
        ingrediente_dependencia = dependencias.get(tipo="ingrediente")
        self.assertEqual(ingrediente_dependencia.elemento_id, ingrediente.pk)
        self.assertEqual(ingrediente_dependencia.valor_snapshot, "5 g")

    def test_version_without_origin_raises_and_records_nothing(self):
        version_sin_origen = Version.objects.create(
            numero=2,
            fecha=date.today(),
            producto=self.producto_a,
            empresa=self.empresa_a,
        )

        with self.assertRaisesRegex(ValueError, "versión de origen"):
            evaluar_reutilizacion(version_sin_origen)

        self.assertFalse(
            informes_models.ReutilizacionConclusion.objects.exists()
        )

    def test_ingredient_added_after_evaluated_stage_is_independent_and_reused(self):
        capturar_dependencias(self.comparacion)
        version_nueva, _ = self.create_derived_version()
        Operacion.objects.create(
            tipo="Adición de aroma",
            orden=2,
            version=version_nueva,
            empresa=self.empresa_a,
        )
        # This ingredient belongs to the later addition, not to the compared stage.
        Ingrediente.objects.create(
            nombre="Aroma",
            cantidad=1,
            unidad="g",
            version=version_nueva,
            empresa=self.empresa_a,
        )

        decisions = evaluar_reutilizacion(version_nueva)

        self.assertEqual(len(decisions), 1)
        decision = decisions[0]
        self.assertEqual(decision.estado, "reutilizada")
        self.assertEqual(decision.aseveracion_origen, self.comparacion)
        self.assertEqual(decision.version_nueva, version_nueva)
        self.assertIn(str(self.revision_origen.pk), decision.fundamento)
        self.assertIn(str(self.comparacion.pk), decision.fundamento)

    def test_out_of_interval_concentration_reopens_comparison_and_dependents(self):
        capturar_dependencias(self.comparacion)
        dependiente = self.create_assertion(
            self.ejecucion_origen,
            texto="El producto conserva la calidad esperada.",
        )
        dependiente.apoyos.add(self.comparacion)
        operacion_independiente = Operacion.objects.create(
            tipo="Envasado",
            orden=2,
            version=self.version_a,
            empresa=self.empresa_a,
        )
        independiente = self.create_assertion(
            self.ejecucion_origen,
            operacion=operacion_independiente,
            texto="El envasado coincide con la práctica documentada.",
        )
        capturar_dependencias(independiente)
        version_nueva, _ = self.create_derived_version(concentration="25")
        Operacion.objects.create(
            tipo="Envasado",
            orden=2,
            version=version_nueva,
            empresa=self.empresa_a,
        )

        decisions = evaluar_reutilizacion(version_nueva)

        self.assertEqual(len(decisions), 3)
        comparacion = self.decision_for(decisions, self.comparacion)
        self.assertEqual(comparacion.estado, "reabierta")
        self.assertIn("Concentración", comparacion.fundamento)
        self.assertIsNone(comparacion.aseveracion_nueva)
        dependiente_decision = self.decision_for(decisions, dependiente)
        self.assertEqual(dependiente_decision.estado, "reabierta")
        self.assertIn(str(self.comparacion.pk), dependiente_decision.fundamento)
        self.assertIn("depende", dependiente_decision.fundamento)
        self.assertEqual(
            self.decision_for(decisions, independiente).estado,
            "reutilizada",
        )

    def test_unchanged_operation_is_reused(self):
        capturar_dependencias(self.comparacion)
        version_nueva, _ = self.create_derived_version()

        decision = evaluar_reutilizacion(version_nueva)[0]

        self.assertEqual(decision.estado, "reutilizada")
        self.assertEqual(decision.aseveracion_origen, self.comparacion)

    def test_changed_parameter_is_reopened(self):
        capturar_dependencias(self.comparacion)
        version_nueva, _ = self.create_derived_version(concentration="30")

        decision = evaluar_reutilizacion(version_nueva)[0]

        self.assertEqual(decision.estado, "reabierta")
        self.assertIn("Concentración", decision.fundamento)

    def test_missing_parameter_is_reopened(self):
        capturar_dependencias(self.comparacion)
        version_nueva, _ = self.create_derived_version(with_parameter=False)

        decision = evaluar_reutilizacion(version_nueva)[0]

        self.assertEqual(decision.estado, "reabierta")
        self.assertIn("Concentración", decision.fundamento)

    def test_assertion_without_recorded_dependencies_is_reopened(self):
        version_nueva, _ = self.create_derived_version()

        decision = evaluar_reutilizacion(version_nueva)[0]

        self.assertEqual(decision.estado, "reabierta")
        self.assertIn("dependencias", decision.fundamento)

    def test_company_b_cannot_read_company_a_reuse_records(self):
        capturar_dependencias(self.comparacion)
        version_nueva, _ = self.create_derived_version()
        decision = evaluar_reutilizacion(version_nueva)[0]

        self.assertNotIn(
            decision,
            informes_models.ReutilizacionConclusion.objects.for_user(self.user_b),
        )
        with self.assertRaises(
            informes_models.ReutilizacionConclusion.DoesNotExist
        ):
            informes_models.ReutilizacionConclusion.objects.for_user(
                self.user_b
            ).get(pk=decision.pk)
        self.assertFalse(
            informes_models.DependenciaAseveracion.objects.for_user(
                self.user_b
            ).exists()
        )

    def test_reuse_models_reject_parents_from_another_company(self):
        ejecucion_b = self.create_execution(
            empresa=self.empresa_b, version=self.version_b
        )
        aseveracion_b = self.create_assertion(ejecucion_b, empresa=self.empresa_b)
        with self.assertRaisesRegex(ValueError, "aseveracion"):
            informes_models.DependenciaAseveracion.objects.create(
                empresa=self.empresa_a,
                aseveracion=aseveracion_b,
                tipo="operacion",
                elemento_id=self.operacion_b.pk,
                valor_snapshot="Mezclado",
            )

        version_b = Version.objects.create(
            numero=2,
            fecha=date.today(),
            producto=self.producto_b,
            empresa=self.empresa_b,
            version_origen=self.version_b,
        )
        with self.assertRaisesRegex(ValueError, "aseveracion_origen"):
            informes_models.ReutilizacionConclusion.objects.create(
                empresa=self.empresa_b,
                aseveracion_origen=self.comparacion,
                version_nueva=version_b,
                estado="reabierta",
                fundamento="Dependencia distinta.",
            )
