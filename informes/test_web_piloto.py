from django.test import Client, TestCase
from django.urls import reverse

from cuentas.models import Empresa, Usuario
from . import models as m, publicacion
from .registro_piloto import registrar_operacion
from .test_registro_piloto import crear_piloto


class WebPilotoTests(TestCase):
    def setUp(self):
        p, auditoria = crear_piloto()
        registrar_operacion(auditoria, empresa_id=p.empresa_id)
        self.run = p.ejecucion
        self.run.transition_to('completada')
        self.rev = m.RevisionInforme.objects.create(empresa=p.empresa, ejecucion=self.run)
        self.admin = Usuario.objects.create(username='admin', is_superuser=True,
                                            empresa=Empresa.objects.create(nombre='Central'))
        self.client.force_login(self.admin)
        self.owner = Client()
        self.owner.force_login(Usuario.objects.create(username='cliente', empresa=p.empresa))
        self.url = reverse('ejecucion_detail', args=[self.run.pk])
        self.detail = reverse('review_detail', args=[self.rev.pk])
        self.a, self.b = self.datos()['filas']

    def datos(self):
        return publicacion.leer(self.admin, self.rev.pk)

    def accion(self, accion, fila=None, status=302, **datos):
        url = reverse('revision_piloto', args=[self.rev.pk, accion])
        if fila:
            datos.update(version=fila['version'], aseveracion=fila['aseveracion_id'], motivo='Razón privada')
        response = self.client.post(url, datos)
        self.assertEqual(response.status_code, status)
        return response

    def iniciar(self):
        self.assertRedirects(self.client.post(reverse('review_start', args=[self.rev.pk])), self.detail)

    def test_revision(self):
        page = self.client.get(self.detail)
        for campo in ('Certeza: hipótesis', 'Dispersión observada.', 'Ensayo breve.', '§2',
                      'metadatos', 'insuficiente',
                      'Se midió.', 'solo en laboratorio', self.a['propuesta']):
            self.assertContains(page, campo)
        self.assertNotContains(self.owner.get(self.url), self.a['texto'])
        self.iniciar()
        self.accion('aprobar', self.a, 409, cientifica='on')
        self.accion('aprobar', self.a, bibliografica='on', cientifica='on')
        self.accion('publicar', status=409, version=self.datos()['version'])
        self.accion('editar', self.a, 409, texto='Cambio obsoleto')
        self.accion('editar', self.datos()['filas'][0], texto='Cambio privado')
        self.assertContains(self.client.get(self.detail), 'nueva auditoría')
        self.accion('aprobar', self.datos()['filas'][0], 409, bibliografica='on', cientifica='on')
        self.assertEqual(self.datos()['filas'][0]['estado'], 'pendiente')

    def publicar(self):
        a, b = self.datos()['filas']
        self.accion('aprobar', a, bibliografica='on', cientifica='on')
        self.accion('excluir', b)
        self.accion('publicar', version=self.datos()['version'])

    def test_versiones(self):
        self.iniciar()
        self.publicar()
        self.assertContains(self.client.get(self.detail), self.a['propuesta'])
        self.accion('corregir')
        self.rev = self.run.revisiones.latest('pk')
        self.accion('editar', self.datos()['filas'][1], texto='Cambio privado')
        page = self.owner.get(self.url)
        self.assertContains(page, self.a['propuesta'])
        for privado in ('Cambio privado', 'Razón privada', self.b['texto'], 'Ensayo breve.'):
            self.assertNotContains(page, privado)
        self.publicar()
        self.assertContains(self.owner.get(self.url), self.a['propuesta'], count=2)

    def test_acceso(self):
        self.iniciar()
        url = reverse('revision_piloto', args=[self.rev.pk, 'publicar'])
        self.assertEqual(self.owner.post(url).status_code, 403)
        self.assertEqual(self.owner.get(self.detail).status_code, 403)
        self.assertEqual(self.client.get(url).status_code, 405)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.admin)
        self.assertEqual(csrf.post(url).status_code, 403)
        for name in ('layers', 'layer', 'assertion_edit', 'return', 'publish'):
            args = [self.rev.pk]
            if name not in ('return', 'publish'):
                args.append(self.a['aseveracion_id'])
            self.assertEqual(self.client.post(reverse('review_' + name, args=args)).status_code, 403)
        self.assertFalse(self.rev.dictamenes.exists())

    def test_sin_copia(self):
        self.run.revisiones.update(estado='publicada')
        for client, url in [(self.owner, self.url), (self.client, self.detail)]:
            self.assertNotContains(client.get(url), self.b['texto'], status_code=404)

    def test_producto_ajeno(self):
        producto = self.run.version.producto
        type(producto).objects.filter(pk=producto.pk).update(empresa=self.admin.empresa)
        self.assertEqual(self.owner.get(self.url).status_code, 404)
        self.assertEqual(self.client.get(self.detail).status_code, 404)
