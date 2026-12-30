from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import connections
from django.test import TransactionTestCase

from cuentas.models import Empresa, Usuario
from . import models as m, publicacion
from .privacidad import PilotBlocked
from .registro_piloto import registrar_operacion
from .test_registro_piloto import crear_piloto


class PublicacionTests(TransactionTestCase):
    def setUp(self):
        p, a = crear_piloto()
        self.op = registrar_operacion(a, empresa_id=p.empresa_id)
        self.run = p.ejecucion
        self.run.transition_to('completada')
        self.rev = m.RevisionInforme.objects.create(empresa=p.empresa, ejecucion=self.run)
        self.rev.transition_to('en_revision')
        self.user = Usuario.objects.create(username='admin', is_superuser=True,
                                          empresa=Empresa.objects.create(nombre='Central'))
        self.args = self.user, self.rev.pk
        self.api = publicacion
        self.a, self.b = self.leer()['filas']

    def leer(self):
        return self.api.leer(*self.args)

    def decidir(self, fila, estado='aprobada', **kwargs):
        self.api.decidir(*self.args, fila['aseveracion_id'], fila['version'], estado,
                         kwargs.pop('motivo', 'Revisé el pasaje'),
                         bibliografica=kwargs.get('bib', True), cientifica=kwargs.get('cien', True))

    def publicar(self):
        return self.api.publicar(*self.args, self.leer()['version'])

    def test_limites(self):
        for fila, opciones in [(self.b, {}), (self.a, {'bib': False}), (self.a, {'cien': 'on'}),
                               (self.a, {'motivo': '  '})]:
            with self.assertRaises(PilotBlocked):
                self.decidir(fila, **opciones)
        self.assertFalse(self.rev.dictamenes.exists())
        self.decidir(self.a, 'excluida')
        self.decidir(self.b, 'excluida')
        with self.assertRaises(PilotBlocked):
            self.publicar()
        Usuario.objects.filter(pk=self.user.pk).update(is_active=False)
        with self.assertRaises(PilotBlocked):
            self.leer()
        Usuario.objects.filter(pk=self.user.pk).update(is_active=True, is_superuser=False)
        with self.assertRaises(PilotBlocked):
            self.leer()

    def test_edicion_y_correccion(self):
        self.assertEqual(self.a['hallazgos'][0]['fuente']['pasaje'], 'Dispersión observada.')
        self.decidir(self.a)
        with self.assertRaises(PilotBlocked):
            self.publicar()
        self.decidir(self.b, 'excluida')
        antes = self.leer()
        a, b = antes['filas']
        pk = a['aseveracion_id']
        self.api.editar(*self.args, pk, a['version'], 'Otro texto', 'Corrección')
        nueva, intacta = self.leer()['filas']
        self.assertEqual(intacta['version'], b['version'])
        self.assertEqual(nueva['estado'], 'pendiente')
        self.assertEqual(m.EdicionAseveracion.objects.get().motivo, 'Corrección')
        for fila in (a, nueva):
            with self.assertRaises(PilotBlocked):
                self.decidir(fila)
        with self.assertRaises(PilotBlocked):
            self.publicar()
        self.api.editar(*self.args, pk, nueva['version'], a['texto'], 'Restauración')
        self.decidir(self.leer()['filas'][0])
        with self.assertRaises(PilotBlocked):
            self.api.publicar(*self.args, antes['version'])
        pub = self.publicar()
        self.assertEqual(pub.snapshot, [a['propuesta']])
        self.assertEqual(m.Aseveracion.objects.get(pk=pk).verificacion, 'pending')
        otra = self.api.corregir(*self.args)
        with self.assertRaises(PilotBlocked):
            self.api.corregir(*self.args)
        self.args = self.user, otra.pk
        self.assertEqual([f['estado'] for f in self.leer()['filas']], ['pendiente'] * 2)
        self.decidir(self.leer()['filas'][0])
        self.decidir(self.leer()['filas'][1], 'excluida')
        self.assertEqual(self.publicar().numero, 2)
        pub.refresh_from_db()
        self.assertEqual(pub.snapshot, [a['propuesta']])
        self.rev.ejecucion = m.EjecucionAnalisis.objects.create(empresa=self.run.empresa, version=self.run.version)
        with self.assertRaises(ValueError):
            self.rev.save()

    def test_guardas(self):
        with self.assertRaises(ValueError):
            self.rev.transition_to('publicada')

    def test_aislamiento(self):
        self.run.aseveraciones.update(empresa=self.user.empresa)
        with self.assertRaises(PilotBlocked):
            self.leer()

    def test_publicacion_concurrente(self):
        self.decidir(self.a)
        self.decidir(self.b, 'excluida')
        version = self.leer()['version']
        barrera = Barrier(2)

        def intentar(_):
            try:
                barrera.wait(timeout=5)
                return self.api.publicar(*self.args, version).numero
            except PilotBlocked:
                return 0
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(intentar, range(2)), [0, 1])
        self.assertEqual(m.PublicacionPiloto.objects.count(), 1)
