import json
from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.usage import RunUsage

from . import test_investigador
from .models import PilotSearch
from .privacidad import PilotBlocked


def juicio(doc=0, indice=0, respaldo='directo', **changes):
    return dict(id=f'D{doc+1}F{indice+1}', respaldo=respaldo,
                aplicabilidad='coincide', motivo='Se midió el mismo resultado.',
                alimento='Papas', tratamiento='Fritura', resultado='Mayor absorción',
                limites='Solo la muestra estudiada') | changes


def unidad(texto, *fuentes):
    return dict(texto=texto, autonoma=True, hallazgos=list(fuentes))


class AuditorTests(TestCase):
    setUp = test_investigador.InvestigatorTests.setUp
    investigate = test_investigador.InvestigatorTests.investigate

    def audit(self, lote, unidades, during=None, fallos=None):
        from .auditor import auditar

        def respond(messages, info):
            self.assertFalse(info.function_tools)
            self.assertEqual(len(messages), 1)
            data = json.loads(messages[0].parts[-1].content)
            self.inputs.append(data)
            self.guides.append(messages[0].instructions)
            self.schemas.append(info.output_tools[0].parameters_json_schema)
            if fallos and len(self.inputs) in fallos:
                output = fallos[len(self.inputs)]
            elif 'atomo' in data:
                item = next(x for x in unidades if x['texto'] == data['atomo'])
                output = dict(hallazgos=item['hallazgos'])
            else:
                output = dict(atomos=[dict(texto=x['texto'], autonoma=x['autonoma'])
                                      for x in unidades])
            if during:
                during()
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, output)])

        self.inputs = []
        self.guides = []
        self.schemas = []
        self.usage = RunUsage()
        return auditar(lote, model=FunctionModel(respond), usage=self.usage)

    def test_solo_el_contraste_distingue_transferencia_de_ausencia(self):
        self.claim['texto'] = 'El tostado oscureció el grano.'

        def leer(item):
            if item.pmid:
                return 'texto_completo', 'En el grano solo se midió el peso.'
            if item.doi == '10.1000/a':
                return 'texto_completo', 'El tostado oscureció la corteza de pan.'
            return None

        lote = self.investigate(leer)
        contraste = unidad(self.claim['texto'],
            juicio(respaldo='extrapolacion', aplicabilidad='no_coincide',
                   motivo='El cambio de color se observó en otra matriz.'),
            juicio(1, respaldo='insuficiente', aplicabilidad='incierta',
                   motivo='No se observó ni se midió un cambio de color.'))
        atom, = self.audit(lote, [contraste]).atomos
        self.assertEqual(self.usage.requests, 2)
        self.assertEqual([h.respaldo for h in atom.hallazgos],
                         ['extrapolacion', 'insuficiente', 'inaccesible'])
        self.assertFalse(atom.elegible)
        particion, juicio_guia = self.guides
        self.assertNotIn('extrapolacion', particion)
        self.assertIn('resultado transferible', juicio_guia)
        self.assertIn('qué cambia', juicio_guia)
        self.assertIn('afinidad temática', juicio_guia)

    def test_comprueba_coherencia_antes_de_emitir_directo_incluso_al_reparar(self):
        lote = self.investigate()
        respuesta = unidad(self.claim['texto'], juicio(), juicio(1))
        error = dict(hallazgos=[juicio(limites='No consta'), juicio(1)])
        with self.assertRaises(PilotBlocked):
            self.audit(lote, [respuesta], fallos={2: error, 3: error})
        self.assertEqual(len(self.guides), 3)
        self.assertEqual(self.inputs[1], self.inputs[2])
        for guia in self.guides[1:]:
            self.assertIn('Antes de emitir directo', guia)
            self.assertIn('motivo, alimento, tratamiento, resultado y limites', guia)

    def test_esquema_solicita_evidencia_antes_de_decidir_sin_suplir_ausencias(self):
        lote = self.investigate()
        invalidos = [juicio(limites='No consta'),
                     juicio(alimento='No consta', tratamiento='No consta', resultado='No consta')]
        fallos = {i: dict(hallazgos=[item, juicio(1)]) for i, item in enumerate(invalidos, 2)}
        with self.assertRaises(PilotBlocked):
            self.audit(lote, [unidad(self.claim['texto'])], fallos=fallos)
        self.assertEqual(self.usage.requests, 3)
        _, primero, reparacion = self.schemas
        self.assertEqual(primero, reparacion)
        campos = ['id', 'alimento', 'tratamiento', 'resultado', 'limites', 'motivo',
                  'aplicabilidad', 'respaldo']
        item = primero['properties']['hallazgos']['items']
        if '$ref' in item:
            item = primero['$defs'][item['$ref'].split('/')[-1]]
        self.assertEqual(list(item['properties']), campos)
        self.assertCountEqual(item['required'], campos)
        self.assertIn('alcance', item['properties']['limites']['description'])
        self.assertIn('no consta', item['properties']['respaldo']['description'])

    def test_contraejemplo_no_seleccionado_y_desacuerdo(self):
        body = 'Uptake increased.\nUptake decreased.'
        lote = self.investigate(lambda item: ('texto_completo', body) if item.pmid else None)
        self.assertNotIn('decreased', repr(lote))
        self.assertNotIn('decreased', str(list(PilotSearch.objects.values())))
        result = self.audit(lote, [unidad(self.claim['texto'], juicio(), juicio(1, 1,
            'contradiccion', motivo='El cambio fue en sentido contrario.'))])
        claim = self.claim['texto']
        self.assertEqual(self.inputs, [dict(afirmacion=claim), dict(
            afirmacion=claim, atomo=claim, pasajes={
                'D1F1': 'Uptake increased.', 'D2F1': 'Uptake increased.', 'D2F2': 'Uptake decreased.'})])
        self.assertIs(result.usage, self.usage)
        self.assertEqual(result.usage.requests, 2)
        self.assertEqual(result.scope, self.scope)
        atom, = result.atomos
        self.assertFalse(atom.elegible)
        pro, contra, meta = atom.hallazgos
        self.assertEqual(pro.respaldo, 'directo')
        self.assertEqual(contra.fuente.pasaje, 'Uptake decreased.')
        self.assertEqual(contra.fuente.ubicacion, 'texto_completo[18:35]')
        self.assertEqual(contra.fuente.identificador, 'pmid:42')
        self.assertEqual(meta.respaldo, 'inaccesible')
        with self.assertRaises(FrozenInstanceError):
            atom.texto = 'Otra'

    def test_compuesta_sin_omitir_ni_agregar(self):
        first, second = 'Puede aumentar la absorción.', 'Se reduce la humedad.'
        self.claim['texto'] = first + ' ' + second
        lote = self.investigate()
        a = unidad(first, juicio(), juicio(1))
        b = unidad(second, juicio(respaldo='parcial'), juicio(1, respaldo='insuficiente'))
        atoms = self.audit(lote, [a, b]).atomos
        self.assertEqual([(x.texto, x.original, x.elegible) for x in atoms],
                         [(first, self.claim['texto'], True), (second, self.claim['texto'], False)])
        for invalid in ([], [a], [b, a], [a, b, b], [a, b | dict(texto='Otra.')]):
            with self.assertRaises(PilotBlocked):
                self.audit(lote, invalid)
            self.assertEqual(self.inputs, [dict(afirmacion=self.claim['texto'])] * 2)

    def test_repara_solo_segundo_dictamen_y_conserva_discrepancias(self):
        first, second = 'Puede aumentar la absorción.', 'Se reduce la humedad.'
        claim = self.claim['texto'] = first + ' ' + second
        body = 'Uptake increased.\nUptake decreased.'
        lote = self.investigate(lambda item: ('texto_completo', body) if item.pmid else None)
        a = unidad(first, juicio(), juicio(1))
        b = unidad(second, juicio(1, 1, 'contradiccion'), juicio(), juicio(1, respaldo='parcial'))
        for error in ('{', dict(hallazgos=[juicio(), juicio(1), juicio(1, motivo='Error simulado')])):
            result = self.audit(lote, [a, b], fallos={3: error})
            self.assertEqual(result.usage.requests, 4)
            self.assertEqual([p.get('atomo') for p in self.inputs], [None, first, second, second])
            self.assertEqual(self.inputs[2], self.inputs[3])
            self.assertEqual(self.inputs[2]['afirmacion'], claim)
            self.assertNotIn('Error simulado', str(self.inputs))
            self.assertEqual([h.respaldo for h in result.atomos[1].hallazgos],
                             ['contradiccion', 'directo', 'parcial', 'inaccesible'])
            self.assertFalse(result.atomos[1].elegible)

    def test_sin_reparar_datos_privados_ni_transporte(self):
        lote = self.investigate()
        for bad in (juicio(motivo='Precio reservado'), juicio(id='Precio reservado'),
                    juicio(id='D0F1', limites='Precio reservado')):
            with self.assertRaises(PilotBlocked):
                self.audit(lote, [unidad(self.claim['texto'], bad, juicio(1))])
            self.assertEqual(len(self.inputs), 2)

        def fail():
            raise RuntimeError('Transporte')

        with self.assertRaises(PilotBlocked):
            self.audit(lote, [], fail)
        self.assertEqual(len(self.inputs), 1)

    def test_invalida_referencias_contexto_y_mutaciones(self):
        lote = self.investigate()
        for findings in ([juicio(id='D01F1'), juicio(1)], [juicio(limites='No consta'), juicio(1)],
                         [juicio()], [juicio(), juicio()], [juicio(), juicio(2)],
                         [juicio(), juicio(1, -1)], [juicio(), juicio(1, 1)],
                         *([juicio(**{k: ' '}), juicio(1)] for k in (
                             'motivo', 'alimento', 'tratamiento', 'resultado', 'limites')),
                         [juicio(ubicacion='p. 9'), juicio(1)], [juicio(motivo='Precio reservado'), juicio(1)]):
            with self.assertRaises(PilotBlocked) as error:
                self.audit(lote, [unidad(self.claim['texto'], *findings)])
            self.assertIsNone(error.exception.__context__)
        lote.candidatas.clear()
        with self.assertRaises(PilotBlocked):
            self.audit(lote, [])
        self.assertFalse(self.inputs)

    def test_revalida_ambito_antes_y_despues(self):
        lote = self.investigate()
        response = [unidad(self.claim['texto'], juicio(), juicio(1))]
        # El proveedor simulado se ejecuta en otro hilo, sin conexión Django.
        policy = self.scope._policy()
        with patch.object(type(self.scope), '_policy', return_value=policy) as guard:
            def revoke():
                guard.side_effect = PilotBlocked

            with self.assertRaises(PilotBlocked):
                self.audit(lote, response, revoke)
            self.assertEqual(len(self.inputs), 1)
            with self.assertRaises(PilotBlocked):
                self.audit(lote, response)
            self.assertFalse(self.inputs)

    def test_no_eleva_directo_inaplicable_o_corte_de_negacion(self):
        self.claim['texto'] = 'No aumenta la absorción.'
        lote = self.investigate()
        with self.assertRaises(PilotBlocked):
            self.audit(lote, [unidad(self.claim['texto'], juicio(aplicabilidad='incierta'), juicio(1))])
        atoms = self.audit(lote, [unidad('No', juicio(), juicio(1)),
                                  unidad('aumenta la absorción.', juicio(), juicio(1))]).atomos
        self.assertFalse(any(a.elegible for a in atoms))

    def test_contrato_v1_con_dictamen_simulado_no_mide_acierto(self):
        path = Path(__file__).resolve().parents[1] / 'investigacion/tests/referencia/inputs-v1.json'
        casos = json.loads(path.read_text())
        self.claim['fragmentos'] = ['D1F1', 'D2F1', 'D3F1']
        for key, label, reason in (
            ('A', 'directo', 'Se describe el mecanismo térmico.'),
            ('F', 'extrapolacion', 'Se variaron ingredientes, no se optimizó el tiempo.'),
            ('G', 'insuficiente', 'No se estudió la fritura; no es evidencia contraria.'),
        ):
            case = casos[key]
            self.claim['texto'] = case['claim']
            # Texto sintético de prueba: la observación v1 NO es cita del artículo.
            body = 'Paráfrasis de prueba: ' + case['observation']
            lote = self.investigate(lambda _: ('texto_completo', body))
            findings = [juicio(i, respaldo=label, motivo=reason,
                               aplicabilidad='coincide' if key == 'A' else 'no_coincide',
                               alimento='Sustratos' if key == 'A' else 'Muestra del estudio',
                               tratamiento='Calentamiento', resultado=case['observation']) for i in range(3)]
            atom, = self.audit(lote, [unidad(case['claim'], *findings)]).atomos
            self.assertEqual(atom.elegible, key == 'A')
            self.assertEqual(atom.hallazgos[0].respaldo, label)
