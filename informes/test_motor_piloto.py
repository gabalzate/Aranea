import json
from unittest.mock import Mock, patch

from django.test import TestCase
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from productos.models import Operacion

from . import test_investigador
from .models import EjecucionAnalisis, Piloto, PilotSearch, RevisionInforme
from .pipeline import ejecutar_diagnostico, solicitar_diagnostico
from .privacidad import PilotBlocked
from .test_auditor import juicio


class MotorTests(TestCase):
    def setUp(self):
        test_investigador.InvestigatorTests.setUp(self)
        previo = EjecucionAnalisis.objects.get(pk=self.scope.ejecucion_id)
        previo.transition_to(previo.Estado.FALLIDA)
        self.version = previo.version
        self.par = (previo.empresa_id, previo.version_id)
        self.modelo = self.enterContext(patch('informes.pipeline.modelo_actual', return_value='fijo'))
        self.auditorias = 0
        self.fallar = None

        def responder(messages, info):
            self.assertFalse(info.function_tools)
            self.prompts.append(str(messages))
            data = json.loads(messages[0].parts[-1].content)
            if 'atomo' in data:
                self.auditorias += 1
                if self.auditorias == self.fallar:
                    raise RuntimeError('Precio reservado')
                salida = dict(hallazgos=[juicio(), juicio(1, respaldo='insuficiente')])
            elif 'afirmacion' in data:
                salida = dict(atomos=[dict(texto=self.claim['texto'], autonoma=True)])
            else:
                salida = {'candidatas': [self.claim]}
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, salida)])

        self.proveedores = Mock(return_value=(FunctionModel(responder), self.clients))

    def solicitar(self):
        with self.settings(PILOTO_DIAGNOSTICOS=(self.par,)):
            return solicitar_diagnostico(self.version)

    def test_sin_permiso_exacto_no_reclasifica(self):
        empresa, version = self.par
        with self.settings(PILOTO_DIAGNOSTICOS=((empresa + 1, version), (empresa, version + 1))):
            run = solicitar_diagnostico(self.version)
        self.assertEqual(run, self.solicitar())
        self.assertFalse(Piloto.objects.exists())

    def test_legado_con_instancia_anterior_conserva_inicio(self):
        from investigacion import ResearchResult
        run = solicitar_diagnostico(self.version)
        otro = EjecucionAnalisis.objects.get(pk=run.pk)
        otro.transition_to(run.Estado.EJECUTANDO)
        otro.intentos = 1
        otro.save(update_fields=['intentos'])
        otro.transition_to(run.Estado.FALLIDA)
        research = Mock(return_value=ResearchResult(summary='Resumen', claims=[]))
        revision = ejecutar_diagnostico(run, research=research)
        research.assert_called_once()
        self.assertEqual(revision.estado, RevisionInforme.Estado.EN_COLA)
        run.refresh_from_db()
        self.assertEqual((run.estado, run.intentos), (run.Estado.COMPLETADA, 1))

    def test_marca_persistida_no_admite_otra_empresa(self):
        run = self.solicitar()
        run.empresa_id += 1
        research = Mock()
        with self.assertRaises(EjecucionAnalisis.DoesNotExist):
            ejecutar_diagnostico(run, research=research)
        research.assert_not_called()
        run.refresh_from_db()
        self.assertEqual((run.estado, run.intentos), (run.Estado.PENDIENTE, 0))

    def test_tarea_no_consulta_tras_fallo_de_base(self):
        from django.db import DatabaseError, transaction
        from .tasks import ejecutar_diagnostico_task

        def fallo(run):
            run.refresh_from_db()
            transaction.set_rollback(True)
            raise DatabaseError('Dato reservado')

        run = self.solicitar()
        with patch('informes.tasks.ejecutar_diagnostico', side_effect=fallo):
            with self.assertLogs('informes.tasks', level='ERROR') as logs, transaction.atomic():
                self.assertIsNone(ejecutar_diagnostico_task(run.pk))
        self.assertEqual(logs.output, ['ERROR:informes.tasks:Investigación no disponible.'])

    def test_marca_atomica(self):
        with patch.object(Piloto.objects, 'create', side_effect=ValueError):
            with self.assertRaises(ValueError):
                self.solicitar()
        self.assertFalse(self.version.ejecuciones_analisis.filter(estado='pendiente').exists())

    def test_fallo_tardio_y_reanudacion_sin_repetir_cierre(self):
        Operacion.objects.create(empresa_id=self.par[0], version=self.version, tipo='Heating', orden=2)
        run = self.solicitar()
        self.assertTrue(Piloto.objects.filter(ejecucion=run).exists())
        self.modelo.return_value = 'otro'
        self.fallar = 2
        with self.assertRaises(PilotBlocked) as error:
            ejecutar_diagnostico(run, proveedores_piloto=self.proveedores)
        self.assertIsNone(error.exception.__context__)
        run.refresh_from_db()
        self.assertEqual(run.estado, run.Estado.FALLIDA)
        self.assertNotIn('Precio', run.detalle_fallo + str(self.prompts) + str(self.provider.mock_calls))
        self.assertFalse(run.revisiones.exists())
        self.assertEqual(run.piloto.operaciones.count(), 1)
        self.assertEqual(run.resoluciones.count(), 1)
        self.assertEqual(run.piloto.mediciones.count(), 5)
        self.assertTrue(run.piloto.mediciones.filter(etapa='auditor', parcial=True).exists())
        self.assertEqual(run.costos_intentos.count(), 1)
        stale = EjecucionAnalisis.objects.get(pk=run.pk)
        revision = ejecutar_diagnostico(run, proveedores_piloto=self.proveedores)
        self.assertEqual(revision.estado, RevisionInforme.Estado.EN_COLA)
        self.assertEqual(run.estado, run.Estado.COMPLETADA)
        self.assertEqual(run.aseveraciones.count(), 2)
        self.assertEqual(run.piloto.mediciones.count(), 8)
        self.assertEqual(run.costos_intentos.count(), 2)
        self.assertEqual(self.auditorias, 3)
        with self.assertRaises(ValueError):
            ejecutar_diagnostico(stale, proveedores_piloto=self.proveedores)
        self.assertEqual([c.args for c in self.proveedores.call_args_list], [('fijo',), ('fijo',)])

    def test_sin_documentos_y_sin_fallback(self):
        run = self.solicitar()
        legacy = Mock()
        with self.assertRaises(PilotBlocked):
            ejecutar_diagnostico(run, research=legacy)
        legacy.assert_not_called()
        self.provider.search.return_value = []
        ejecutar_diagnostico(run, proveedores_piloto=self.proveedores)
        self.assertEqual(run.piloto.operaciones.get().atomos, [])
        self.assertEqual(run.resoluciones.get().resultado, 'pendiente')
        self.assertFalse(self.prompts)

    def test_tarea_no_repite_fallo_ni_registra_excepcion(self):
        from .tasks import ejecutar_diagnostico_task
        run = self.solicitar()
        self.fallar = 1
        with patch('informes.motor_piloto._proveedores', self.proveedores):
            with self.assertLogs('informes.tasks', level='ERROR') as logs:
                ejecutar_diagnostico_task(run.pk, solo_pendiente=True)
            self.assertEqual(logs.output, ['ERROR:informes.tasks:Investigación no disponible.'])
            self.assertIsNone(ejecutar_diagnostico_task(run.pk, solo_pendiente=True))
            self.assertEqual(self.auditorias, 1)
            self.assertEqual(ejecutar_diagnostico_task(run.pk).estado, RevisionInforme.Estado.EN_COLA)

    def test_sombra_sin_persistencia_salvo_cache_privada(self):
        run = solicitar_diagnostico(self.version)
        run.transition_to(run.Estado.EJECUTANDO)
        run.intentos = 1
        run.save(update_fields=['intentos'])
        from .motor_piloto import sombra
        resultados, detalles = sombra(run, proveedores=self.proveedores)
        self.assertEqual(len(resultados), 1)
        self.assertEqual(len(detalles), 3)
        self.assertEqual(resultados[0].uso_investigador.requests, 1)
        self.assertEqual(resultados[0].auditoria.usage.requests, 2)
        self.assertTrue(PilotSearch.objects.filter(ejecucion=run).exists())
        self.assertFalse(Piloto.objects.exists())
        for tabla in (run.revisiones, run.aseveraciones, run.resoluciones, run.costos_intentos):
            self.assertFalse(tabla.exists())
        run.refresh_from_db()
        self.assertEqual(run.estado, run.Estado.EJECUTANDO)
