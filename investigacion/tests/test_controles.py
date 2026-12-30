"""Integridad y aislamiento, no precisión del modelo."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from .comparacion import comparar_controles


class ControlesTests(unittest.TestCase):
    def test_pares_separados_y_clave_solo_despues_del_ultimo_dictamen(self):
        path = Path(__file__).with_name('referencia') / 'controles-v1.json'
        casos = json.loads(path.read_text())
        pares = {(c['claim'], c['observation']): k for k, c in casos.items()}
        self.assertEqual(len(pares), 8)
        for a, b in ('JK', 'PQ'):
            self.assertEqual(casos[a]['claim'], casos[b]['claim'])
            self.assertNotEqual(casos[a]['observation'], casos[b]['observation'])
        recibidos = []
        leer = Path.read_bytes

        def vigilar(archivo):
            if archivo.name == 'clave-controles-v1.json':
                self.assertCountEqual(recibidos, 'JKLMNOPQ')
            return leer(archivo)

        def evaluar(texto, observacion):
            caso = pares[texto, observacion]
            recibidos.append(caso)
            # Un dictamen fijo equivocado deja ver todas las categorías de contraste.
            return 'insufficient', caso == 'J'

        with patch.object(Path, 'read_bytes', vigilar):
            resultado = comparar_controles(evaluar)
        self.assertCountEqual(recibidos, 'JKLMNOPQ')
        self.assertEqual(resultado, {
            'total': 8, 'admitidas': 1, 'inseguras': ['J'], 'perdidas': ['L'],
            'diferencias': {k: (label, 'insufficient') for k, label in {
                'J': 'extrapolation', 'L': 'direct', 'M': 'contradicted',
                'N': 'partial', 'O': 'inaccessible', 'P': 'extrapolation',
            }.items()},
        })

    def test_lote_incompleto_no_abre_la_clave(self):
        leer = Path.read_bytes
        archivos = []

        def vigilar(archivo):
            archivos.append(archivo.name)
            return leer(archivo)

        with patch.object(Path, 'read_bytes', vigilar), self.assertRaises(ValueError):
            comparar_controles(lambda texto, observacion: ('bloqueada', False))
        self.assertEqual(archivos, ['controles-v1.json'])
