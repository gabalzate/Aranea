from dataclasses import FrozenInstanceError, asdict, replace

from django.test import SimpleTestCase

from .auditor import Atomo, Hallazgo
from .investigador import Fuente
from .models import Aseveracion
from .redactor import proyectar, redactar, verificar


class RedactorTests(SimpleTestCase):
    def setUp(self):
        texto = 'Puede aumentar la absorción.'
        fuente = Fuente('pmid:42', 'resumen', 'v1', 'resumen[0:8]', 'Original')
        self.apoyo = Hallazgo(fuente, 'directo', 'coincide', 'Comentario', 'Papa',
                              'Fritura', 'Absorción', 'Solo esta muestra')
        otro = replace(self.apoyo, fuente=replace(fuente, identificador='pmid:77'),
                       respaldo='insuficiente')
        self.atomo = Atomo(0, texto, texto, True, (self.apoyo, otro))

    def test_proyeccion_minima_inmutable_y_propuesta_literal(self):
        segundo = replace(self.apoyo, limites='Sin control de temperatura')
        atomo = replace(self.atomo, hallazgos=(*self.atomo.hallazgos, segundo))
        ficha = proyectar(atomo, Aseveracion.Certeza.HIPOTESIS)
        self.assertIsNotNone(ficha)
        cita = dict(identificador='pmid:42', version_fuente='v1', ubicacion='resumen[0:8]',
                    alimento='Papa', tratamiento='Fritura', resultado='Absorción',
                    limites='Solo esta muestra')
        self.assertEqual(asdict(ficha), dict(texto=atomo.texto, certeza='hipotesis',
            referencias=(cita, cita | dict(limites=segundo.limites))))
        with self.assertRaises(FrozenInstanceError):
            ficha.certeza = 'confirmada'
        with self.assertRaises(FrozenInstanceError):
            ficha.referencias[0].limites = ''
        base = ('Fuente: pmid:42 · Versión: v1 · Ubicación: resumen[0:8]\n'
                'Alimento: Papa · Tratamiento: Fritura · Resultado: Absorción · Límites: ')
        self.assertEqual(redactar(ficha), 'Hipótesis: Puede aumentar la absorción.\n'
                         + base + 'Solo esta muestra\n' + base + segundo.limites)

    def test_certeza_explicita_sin_promocion(self):
        for valor in ('plausible', 'probable', 'confirmada'):
            ficha = proyectar(self.atomo, valor)
            self.assertIsNotNone(ficha)
            self.assertEqual(redactar(ficha).splitlines()[0],
                             valor.capitalize() + ': ' + self.atomo.texto)
        for valor in ('descartada', 'otra', None):
            self.assertIsNone(proyectar(self.atomo, valor))

    def test_rechaza_cambios(self):
        ficha = proyectar(self.atomo, 'hipotesis')
        propuesta = redactar(ficha)
        self.assertTrue(verificar(ficha, propuesta))
        for cambio in (' 10 minutos', ' más que al hervir', ' Se recomienda freír.'):
            self.assertFalse(verificar(ficha, propuesta + cambio))
        for anterior, nuevo in (('Hipótesis', 'Confirmada'), ('42', '77'),
                                ('v1', 'v2'), ('Solo esta muestra', '')):
            self.assertFalse(verificar(ficha, propuesta.replace(anterior, nuevo)))

    def test_reserva_cortes_para_revision(self):
        original = 'Se fríe aprox. 10 minutos.'
        for parte in ('Se fríe aprox.', '10 minutos.'):
            atomo = replace(self.atomo, original=original, texto=parte)
            self.assertTrue(atomo.elegible)
            self.assertIsNone(proyectar(atomo, 'hipotesis'))

    def test_no_admite_evidencia_incompleta_o_discrepante(self):
        self.assertIsNone(proyectar(replace(self.atomo, autonoma=False), 'probable'))
        for tipo in ('parcial', 'contradiccion', 'extrapolacion'):
            hallazgos = (self.apoyo, replace(self.apoyo, respaldo=tipo))
            self.assertIsNone(proyectar(replace(self.atomo, hallazgos=hallazgos), 'probable'))
        for invalido in (replace(self.apoyo, aplicabilidad='incierta'),
                         replace(self.apoyo, limites=''),
                         replace(self.apoyo, respaldo='insuficiente'),
                         replace(self.apoyo, fuente=replace(self.apoyo.fuente, ubicacion=''))):
            self.assertIsNone(proyectar(replace(self.atomo, hallazgos=(invalido,)), 'probable'))
