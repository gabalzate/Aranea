import json
from pathlib import Path
from unittest.mock import Mock, patch

from django.test import SimpleTestCase
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.usage import RunUsage

from informes.auditor import auditar
from informes.investigador import Candidata, Fuente, Investigacion, _Corpus
from informes.redactor import proyectar, redactar, verificar


# Guion manual del doble, no un clasificador. Un fragmento por ejemplo accesible.
GUION = {
    'Al calentar': 'directo', 'Las papas absorben': 'parcial',
    'Los poros': 'extrapolacion', 'Acidificar': 'extrapolacion',
    'El licopeno': 'parcial', 'El tiempo': 'insuficiente',
    'Las papas pierden': 'insuficiente', 'El tostado': 'contradiccion',
    'El secado': 'directo', 'La molienda': 'contradiccion',
}
ETIQUETAS = dict(directo='direct', parcial='partial', extrapolacion='extrapolation',
                 insuficiente='insufficient', contradiccion='contradicted')


class ComparacionTests(SimpleTestCase):
    def simular(self, claim, observation):
        if observation is None:
            return 'inaccessible', False

        def responder(messages, info):
            self.assertEqual(len(messages), 1)
            data = json.loads(messages[0].parts[-1].content)
            if data == dict(afirmacion=claim):
                output = dict(atomos=[dict(texto=claim, autonoma=True)])
                return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, output)])
            self.assertEqual(data, dict(afirmacion=claim, atomo=claim, pasajes={'D1F1': observation}))
            respaldo, = [v for k, v in GUION.items() if claim.startswith(k)]
            juicio = dict(id='D1F1', respaldo=respaldo,
                          aplicabilidad='coincide', motivo='Respuesta simulada',
                          alimento='Simulado', tratamiento='Simulado',
                          resultado='Simulado', limites='Solo ensayo')
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name,
                                                     dict(hallazgos=[juicio]))])

        scope = Mock()
        fuente = Fuente('simulada', 'resumen', 'ensayo', 'síntesis', observation)
        corpus = _Corpus(scope, (), (claim,), ((fuente,),), ())
        lote = Investigacion(scope, [Candidata(claim, [])], [], RunUsage(), corpus)
        atom, = auditar(lote, model=FunctionModel(responder)).atomos
        finding, = atom.hallazgos
        ficha = proyectar(atom, 'hipotesis')
        if ficha:
            self.assertTrue(verificar(ficha, redactar(ficha)))
        return ETIQUETAS[finding.respaldo], ficha is not None

    def test_ensayo(self):
        from .comparacion import comparar

        info = comparar(self.simular)
        self.assertEqual(info['bibliografia'], dict(total=7, admitidas=7,
                         inseguras=list('BCDEFG'), perdidas=[]))
        self.assertEqual(info['piloto'], dict(total=9, admitidas=1, inseguras=[], perdidas=[]))
        self.assertEqual(info['categorias'], dict(direct=1, partial=2, extrapolation=2,
                         insufficient=2, contradicted=1, inaccessible=1))
        self.assertEqual(info['diferencias'], {})
        self.assertEqual(info['cobertura'], dict(evaluadas=9, previstas=9))
        self.assertEqual(info['piloto_originales'], dict(total=7, admitidas=1,
                         inseguras=[], perdidas=[]))
        print('SIMULACIÓN sin modelo real:', json.dumps(info, sort_keys=True))

    def test_nuevos_fuera_del_patron(self):
        self.assertEqual(self.simular('El secado reduce la humedad del arroz.',
                                     'Tras secar el arroz se midió menos humedad.'),
                         ('direct', True))
        self.assertEqual(self.simular('La molienda aumenta el tamaño de las partículas.',
                                     'El tamaño disminuyó después de moler.'),
                         ('contradicted', False))

    def test_perturbacion_y_orden_de_lectura(self):
        from .comparacion import comparar

        eventos = []
        leer = Path.read_bytes

        def registrar(path):
            eventos.append(path.name)
            return leer(path)

        def invertir(claim, observation):
            eventos.append('evaluar')
            acepta = not claim.startswith('Al calentar')
            return ('direct' if acepta else 'partial'), acepta

        with patch.object(Path, 'read_bytes', registrar):
            info = comparar(invertir)
        self.assertEqual(eventos, ['inputs-v1.json'] + ['evaluar'] * 9 + ['key-v1.json'])
        self.assertEqual(info['piloto'], dict(total=9, admitidas=8,
                         inseguras=list('BCDEFGHI'), perdidas=['A']))
        self.assertEqual(set(info['diferencias']), set('ABCDEFGHI'))
        self.assertEqual(info['diferencias']['G'], ('insufficient', 'direct'))
        self.assertEqual(info['categorias']['inaccessible'], 0)

    def test_no_puntuar_lotes_invalidos(self):
        from .comparacion import comparar

        salida = ('direct', True)
        for error in [None, (salida, salida), ('otro', False), ('direct', 1)]:
            with self.assertRaises(ValueError):
                comparar(lambda *_: error)
        with self.assertRaises(TimeoutError):
            comparar(Mock(side_effect=TimeoutError))
        leer = Path.read_bytes
        for archivo in ['inputs-v1.json', 'key-v1.json']:
            with patch.object(Path, 'read_bytes', lambda p: b'{}' if p.name == archivo else leer(p)):
                with self.assertRaises(ValueError):
                    comparar(lambda *_: salida)
