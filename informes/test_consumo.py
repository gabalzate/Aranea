from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from composicion.pipeline import generar_mejoras
from composicion.test_mejoras import MejorasTestCase
from investigacion import ResearchResult
from investigacion.config import get_settings
from productos.models import Operacion, Version
from telemetria.seleccion import seleccionar_modelo
from telemetria.services import registrar_costo_intento

from .pipeline import ejecutar_diagnostico, solicitar_diagnostico
from .tasks import generar_mejoras_task
from .test_pipeline import runner_research_result


class ConsumoTests(MejorasTestCase):
    def setUp(self):
        super().setUp()
        seleccionar_modelo('modelo-a')

    def operation(self, order):
        Operacion.objects.create(tipo='Heating', orden=order, version=self.version_a,
                                 empresa=self.empresa_a)

    def test_diagnosis_retries_keep_snapshot_and_separate_costs(self):
        self.operation(2)
        run = solicitar_diagnostico(self.version_a)
        seleccionar_modelo('modelo-b')
        self.assertEqual(solicitar_diagnostico(self.version_a).modelo_investigacion, 'modelo-a')
        first = runner_research_result('A', input_tokens=10, output_tokens=2)
        with patch('informes.pipeline.run_research', side_effect=[first, ValueError, first]) as live, patch(
            'telemetria.consumo.monotonic_ns', side_effect=[0, 2000000, 8000000, 9000000, 10000000, 10000000]
        ):
            with self.assertRaises(ValueError):
                ejecutar_diagnostico(run)
            ejecutar_diagnostico(run)
        self.assertEqual([c.kwargs['settings'].nan_model for c in live.call_args_list], ['modelo-a'] * 3)
        failed, resumed = run.costos_intentos.order_by('intento')
        self.assertEqual((failed.duracion_ms, failed.parcial, failed.costo_api), (3, True, Decimal('0.16')))
        self.assertEqual((resumed.duracion_ms, resumed.parcial, resumed.tokens_totales), (0, False, 12))
        registrar_costo_intento(run, intento=2, costo_api=1)
        resumed.refresh_from_db()
        self.assertEqual((resumed.tokens_entrada, resumed.tokens_salida, resumed.costo_api), (10, 2, 1))

    def test_no_calls(self):
        version = Version.objects.create(numero=2, fecha=self.version_a.fecha,
                                         producto=self.producto_a, empresa=self.empresa_a)
        run = solicitar_diagnostico(version)
        with patch('informes.pipeline.run_research') as live:
            ejecutar_diagnostico(run)
        live.assert_not_called()
        cost = run.costos_intentos.get()
        self.assertIsNone(cost.tokens_totales)
        self.assertIsNone(cost.costo_api)
        self.assertIsNone(cost.duracion_ms)

    def test_improvements_snapshot_and_total_only(self):
        self.publicar_diagnostico()
        result = SimpleNamespace(claims=[], token_usage={'total_tokens': 9})
        with patch('composicion.pipeline.run_research', return_value=result) as live:
            run = generar_mejoras_task(self.version_a.pk, modelo='modelo-previo').ejecucion
        self.assertEqual(run.modelo_investigacion, 'modelo-previo')
        self.assertEqual(live.call_args.kwargs['settings'].nan_model, 'modelo-previo')
        cost = run.costos_intentos.get()
        self.assertEqual((cost.tokens_totales, cost.costo_api), (9, Decimal('0.09')))
        self.assertIsNone(cost.tokens_salida)
        self.assertTrue(cost.parcial)

    def test_legacy_job_ignores_web_selection(self):
        self.publicar_diagnostico()
        with patch('composicion.pipeline.run_research', return_value=ResearchResult(summary='A')) as live:
            run = generar_mejoras_task(self.version_a.pk).ejecucion
        self.assertEqual(run.modelo_investigacion, get_settings().nan_model)
        self.assertEqual(live.call_args.kwargs['settings'].nan_model, get_settings().nan_model)
        self.assertTrue(run.costos_intentos.get().parcial)

    def test_direct_improvements_record_zero_even_on_bad_options(self):
        self.publicar_diagnostico()
        result = SimpleNamespace(claims=[SimpleNamespace(text='bad')],
                                 token_usage={'input_tokens': 0, 'output_tokens': 0})
        with patch('composicion.pipeline.run_research', return_value=result), self.assertRaises(ValueError):
            generar_mejoras(self.version_a)
        run = self.version_a.ejecuciones_analisis.get(tipo='mejoras')
        self.assertEqual(run.modelo_investigacion, 'modelo-a')
        cost = run.costos_intentos.get()
        self.assertEqual((cost.tokens_totales, cost.costo_api, cost.parcial), (0, 0, False))
