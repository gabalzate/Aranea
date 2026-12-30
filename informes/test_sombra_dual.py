import json
from unittest.mock import patch

from django.test import TestCase
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.usage import RequestUsage

from . import test_investigador
from .models import EjecucionAnalisis, MedicionPiloto, PilotSearch, Piloto, PublicacionPiloto
from .privacidad import PilotBlocked
from .sombra_dual import sombra_dual
from .test_auditor import juicio


class SombraDualTests(TestCase):
    def setUp(self):
        test_investigador.InvestigatorTests.setUp(self)
        self.run_model = EjecucionAnalisis.objects.get(pk=self.scope.ejecucion_id)
        self.run_model.modelo_investigacion = 'qwen4-35b-a3b'
        self.run_model.intentos = 1
        self.run_model.save(update_fields=['modelo_investigacion', 'intentos'])
        self.calls = []
        self.falla = False
        self.reparar = False
        self.investigador = FunctionModel(self.investigar, model_name='qwen4-35b-a3b')
        self.auditor = FunctionModel(self.auditar, model_name='qwen4-max')

    def datos(self, rol, mensajes, info):
        self.assertFalse(info.function_tools)
        self.assertEqual(len(mensajes), 1)
        self.assertNotIn('Precio reservado', str(mensajes))
        data = json.loads(mensajes[0].parts[-1].content)
        self.calls.append((rol, set(data)))
        return data

    def investigar(self, mensajes, info):
        data = self.datos('35B', mensajes, info)
        if 'texto' in data:
            out = {'D1': 'D1F1', 'D2': 'D2F1'}
        else:
            out = {'candidatas': [dict(self.claim, fragmentos=[]) if self.reparar else self.claim]}
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, out)],
                             usage=RequestUsage(input_tokens=10, output_tokens=3))

    def auditar(self, mensajes, info):
        data = self.datos('Max', mensajes, info)
        if self.falla:
            raise RuntimeError('Precio reservado')
        if 'atomo' in data:
            self.assertEqual(set(data['pasajes']), {'D1F1', 'D2F1'})
            out = {'hallazgos': [juicio(), juicio(1, respaldo='insuficiente')]}
        else:
            out = {'atomos': [dict(texto=data['afirmacion'], autonoma=True)]}
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, out)],
                             usage=RequestUsage(input_tokens=20, output_tokens=7))

    def ejecutar(self):
        return sombra_dual(self.run_model, investigador=self.investigador,
                           auditor=self.auditor, clientes=self.clients)

    def sin_publicar(self):
        run = self.run_model
        run.refresh_from_db()
        self.assertEqual((run.estado, run.intentos, run.modelo_investigacion),
                         ('ejecutando', 1, 'qwen4-35b-a3b'))
        for tabla in (run.aseveraciones, run.resoluciones, run.revisiones, run.costos_intentos,
                      Piloto.objects, PublicacionPiloto.objects, MedicionPiloto.objects):
            self.assertFalse(tabla.exists())

    def test_separacion_de_mensajes_y_contadores_incluida_la_reparacion(self):
        self.reparar = True
        resultados, detalles = self.ejecutar()
        self.assertEqual(self.calls, [('35B', {'documentos', 'temas'}),
                                     ('35B', {'documentos', 'temas', 'texto'}),
                                     ('Max', {'afirmacion'}),
                                     ('Max', {'afirmacion', 'atomo', 'pasajes'})])
        resultado, = resultados
        self.assertEqual(resultado.uso_investigador.requests, 2)
        self.assertEqual(resultado.auditoria.usage.requests, 2)
        self.assertIsNotNone(resultado.fichas[0]['propuesta'])
        self.assertEqual([(d.etapa, d.modelo, d.tokens_entrada, d.tokens_salida, d.tokens_totales)
                          for d in detalles], [('investigador', 'qwen4-35b-a3b', 20, 6, 26),
                                               ('auditor', 'qwen4-max', 40, 14, 54),
                                               ('redactor', None, 0, 0, 0)])
        self.assertTrue(PilotSearch.objects.filter(ejecucion=self.run_model).exists())
        self.sin_publicar()

    def test_no_sustituye_a_max_si_falla(self):
        self.falla = True
        with self.assertRaises(PilotBlocked) as error:
            self.ejecutar()
        self.assertIsNone(error.exception.__context__)
        self.assertNotIn('Precio', str(error.exception))
        self.assertEqual([rol for rol, _ in self.calls], ['35B', 'Max'])
        self.sin_publicar()

    def test_no_envia_datos_si_los_roles_estan_intercambiados(self):
        self.auditor, self.investigador = self.investigador, self.auditor
        with self.assertRaises(PilotBlocked):
            self.ejecutar()
        self.provider.search.assert_not_called()
        self.assertFalse(self.calls)
        self.sin_publicar()

    def test_rechaza_respuesta_de_otro_modelo_aunque_la_fabrica_sea_correcta(self):
        original = self.auditor.request

        async def sustituir(*args, **kwargs):
            response = await original(*args, **kwargs)
            response.model_name = 'otro'
            return response

        with patch.object(self.auditor, 'request', sustituir), self.assertRaises(PilotBlocked):
            self.ejecutar()
        self.assertEqual([rol for rol, _ in self.calls], ['35B', 'Max'])
        self.sin_publicar()
