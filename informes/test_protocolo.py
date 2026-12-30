from unittest.mock import Mock

from django.test import SimpleTestCase
from pydantic import BaseModel
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.usage import RunUsage

from .investigador import Fuente
from .privacidad import PilotBlocked
from .protocolo import FormaInvalida, indexar, pasajes, pedir


class Respuesta(BaseModel):
    id: str


class ProtocoloTests(SimpleTestCase):
    def setUp(self):
        self.envios = []
        self.comprobar = Mock()
        self.uso = RunUsage()

    def test_ids_por_corpus_sin_metadatos_y_con_pasajes_identicos(self):
        a, b, c = [Fuente(str(i), 'resumen', 'v', str(i), 'Igual.') for i in range(3)]
        mapa = indexar(((a, b), (c,)))
        self.assertEqual(mapa, {'D1F1': (0, a), 'D1F2': (0, b), 'D2F1': (1, c)})
        self.assertEqual(pasajes(mapa), {k: 'Igual.' for k in mapa})

    def ejecutar(self, *respuestas, reparar=True, datos=None):
        def responder(messages, info):
            self.assertFalse(info.function_tools)
            self.assertEqual(len(messages), 1)
            self.envios.append(messages)
            item = respuestas[len(self.envios) - 1]
            if isinstance(item, Exception):
                raise item
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, item)])

        def validar(r):
            if r.id == 'reservado':
                raise FormaInvalida
            if r.id == 'privado':
                raise PilotBlocked
            return r.id

        return pedir(model=FunctionModel(responder), usage=self.uso, esquema=Respuesta,
                     instrucciones='Usa solo los datos.', datos=datos or {'tema': 'aceite'},
                     comprobar=self.comprobar, validar=validar, reparar=reparar)

    def test_reparacion_fresca_sin_eco_con_consumo_y_revalidacion(self):
        for fallo in ({'otro': 'reservado'}, {'id': 'reservado'}):
            with self.subTest(fallo=fallo):
                self.setUp()
                self.assertEqual(self.ejecutar(fallo, {'id': 'D1F1'}), 'D1F1')
                self.assertEqual(self.comprobar.call_count, 4)
                self.assertEqual(self.uso.requests, 2)
                self.assertEqual(len(self.envios), 2)
                self.assertNotIn('reservado', str(self.envios[1]))

    def test_nombre_de_salida_desconocido_no_se_ejecuta_ni_se_reenvia(self):
        def responder(messages, info):
            self.assertFalse(info.function_tools)
            self.envios.append(messages)
            nombre = 'desconocida' if len(self.envios) == 1 else info.output_tools[0].name
            return ModelResponse(parts=[ToolCallPart(nombre, {'id': 'D1F1'})])

        resultado = pedir(model=FunctionModel(responder), usage=self.uso, esquema=Respuesta,
                          instrucciones='Devuelve un ID.', datos={'tema': 'aceite'},
                          comprobar=self.comprobar, validar=lambda r: r.id)
        self.assertEqual(resultado, 'D1F1')
        self.assertEqual(self.uso.requests, 2)
        self.assertEqual(self.comprobar.call_count, 4)
        self.assertNotIn('desconocida', str(self.envios[1]))

    def test_una_sola_reparacion_y_ninguna_en_una_reparacion_dirigida(self):
        for reparar, n in ((True, 2), (False, 1)):
            with self.subTest(reparar=reparar):
                self.setUp()
                with self.assertRaises(PilotBlocked) as error:
                    self.ejecutar({}, {}, {'id': 'D1F1'}, reparar=reparar)
                self.assertEqual(len(self.envios), n)
                self.assertEqual(self.uso.requests, n)
                self.assertIsNone(error.exception.__context__)

    def test_no_repite_transporte_ni_privacidad(self):
        for fallo in (TimeoutError('privado'), {'id': 'privado'}):
            with self.subTest(fallo=fallo):
                self.setUp()
                with self.assertRaises(PilotBlocked) as error:
                    self.ejecutar(fallo, {'id': 'D1F1'})
                self.assertIsNone(error.exception.__context__)
                self.assertEqual(len(self.envios), 1)
                self.assertEqual(self.comprobar.call_count, 2)

    def test_revalidar_tras_error_y_antes_de_reparar(self):
        for n in (1, 2):
            with self.subTest(chequeos=n):
                self.setUp()
                self.comprobar.side_effect = [None] * n + [PilotBlocked()]
                with self.assertRaises(PilotBlocked):
                    self.ejecutar({}, {'id': 'D1F1'})
                self.assertEqual(len(self.envios), 1)

    def test_limite_incluye_ids_y_json(self):
        with self.assertRaises(PilotBlocked):
            self.ejecutar({'id': 'D1F1'}, datos={'D1F1': 'a' * 160_000})
        self.assertFalse(self.envios)
