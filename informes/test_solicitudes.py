from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cuentas.models import Empresa
from productos.models import Producto, Version

from .models import EjecucionAnalisis, RevisionInforme


class SolicitudesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.url = reverse('review_queue')
        cls.empresa = Empresa.objects.create(nombre='Empresa de prueba')
        cls.admin = get_user_model().objects.create_superuser(
            username='admin', empresa=Empresa.objects.create(nombre='Plataforma')
        )
        cls.producto = Producto.objects.create(
            empresa=cls.empresa, nombre='Producto de prueba', objetivo='Objetivo privado'
        )
        cls.version = Version.objects.create(
            empresa=cls.empresa, producto=cls.producto, numero=1,
            fecha=date.today(), estado=Version.Estado.CONGELADA,
        )
        cls.diagnostico = EjecucionAnalisis.objects.create(
            empresa=cls.empresa, version=cls.version, detalle_fallo='Error privado'
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def test_pending_without_reviews(self):
        response = self.client.get(self.url)
        for label in ('Producto de prueba · v1', 'Empresa de prueba', 'Pendiente', 'Solicitudes en espera',
                      'No hay informes pendientes de revisión', 'Espera a que termine el diagnóstico',
                      'El análisis aún no ha comenzado.'):
            self.assertContains(response, label)
        self.assertNotContains(response, 'privado')
        self.assertNotContains(response, 'Revisión #')
        self.assertNotContains(response, reverse('ejecucion_detail', args=[self.diagnostico.pk]))
        self.assertEqual(list(response.context['revisiones']), [])
        self.assertFalse(RevisionInforme.objects.exists())
        self.diagnostico.refresh_from_db()
        self.assertEqual(self.diagnostico.estado, 'pendiente')

    def test_tracking_distinguishes_new_draft_from_submission(self):
        tracking = reverse('producto_seguimiento')
        link = self.url + '#solicitudes'
        self.assertContains(self.client.get(tracking), link)
        Version.objects.create(
            empresa=self.empresa, producto=self.producto, numero=2,
            fecha=date.today(), estado=Version.Estado.BORRADOR,
        )
        response = self.client.get(tracking)
        self.assertContains(response, 'Versión 2 · Borrador')
        self.assertContains(response, 'No solicitado')
        self.assertNotContains(response, link)
        self.assertContains(self.client.get(self.url), 'Producto de prueba · v1')

    def test_running_then_ready(self):
        self.diagnostico.transition_to('ejecutando')
        response = self.client.get(self.url)
        self.assertContains(response, 'Ejecutando')
        self.assertContains(response, 'El análisis está en curso.')
        self.assertContains(self.client.get(reverse('producto_seguimiento')), self.url + '#solicitudes')
        self.diagnostico.transition_to('completada')
        self.assertNotContains(self.client.get(self.url), self.producto.nombre)
        review = RevisionInforme.objects.create(empresa=self.empresa, ejecucion=self.diagnostico)
        response = self.client.get(self.url)
        self.assertContains(response, reverse('review_detail', args=[review.pk]))
        self.assertContains(response, self.producto.nombre, count=1)

    def test_excludes_failed_other_types_and_inconsistent_companies(self):
        self.diagnostico.transition_to('ejecutando')
        self.diagnostico.transition_to('fallida')
        runs = EjecucionAnalisis.objects
        runs.create(empresa=self.empresa, version=self.version, tipo='mejoras')
        self.assertNotContains(self.client.get(self.url), self.producto.nombre)
        pending = runs.create(empresa=self.empresa, version=self.version)
        runs.filter(pk=pending.pk).update(empresa=self.admin.empresa)
        self.assertNotContains(self.client.get(self.url), self.producto.nombre)
        Version.objects.filter(pk=self.version.pk).update(empresa=self.admin.empresa)
        self.assertNotContains(self.client.get(self.url), self.producto.nombre)

    def test_pagination(self):
        for _ in range(30):
            EjecucionAnalisis.objects.create(empresa=self.empresa, version=self.version)
        response = self.client.get(self.url)
        self.assertContains(response, 'Producto de prueba · v1', count=30)
        self.assertContains(response, '?pagina=2#solicitudes')
        self.assertContains(self.client.get(self.url, {'pagina': 2}), 'Producto de prueba · v1', count=1)

    def test_read_only_admin(self):
        self.assertEqual(self.client.post(self.url).status_code, 405)
        staff = get_user_model().objects.create_user(username='staff', empresa=self.empresa, is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.logout()
        self.assertRedirects(self.client.get(self.url), f'{reverse("login")}?next={self.url}')
