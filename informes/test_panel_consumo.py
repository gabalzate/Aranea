from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from cuentas.models import Empresa
from productos.models import Producto, Version
from telemetria.models import IntentoCosto
from telemetria.seleccion import modelo_actual, modelos_disponibles

from .models import EjecucionAnalisis


class PanelConsumoTests(TestCase):
    url = '/informes/consumo/'

    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        plataforma = Empresa.objects.create(nombre='Plataforma')
        cls.admin = users.create_superuser(username='admin', empresa=plataforma)
        cls.empresa = Empresa.objects.create(nombre='Sol')
        cls.staff = users.create_user(username='staff', empresa=cls.empresa, is_staff=True)
        cls.producto = Producto.objects.create(empresa=cls.empresa, nombre='Pan', objetivo='privado')

    def setUp(self):
        self.client.force_login(self.admin)
        settings = patch('telemetria.seleccion.get_settings')
        config = settings.start().return_value
        self.addCleanup(settings.stop)
        config.nan_model = 'inicial'
        config.nan_embedding_model = 'vectores'

    def corrida(self, numero, modelo=None, tipo='diagnostico', intentos=1):
        version = Version.objects.create(
            empresa=self.empresa, producto=self.producto, numero=numero, fecha=date.today(),
        )
        return EjecucionAnalisis.objects.create(
            empresa=self.empresa, version=version, modelo_investigacion=modelo, tipo=tipo,
            estado='ejecutando', intentos=intentos, detalle_fallo='error reservado',
        )

    def test_acceso_y_csrf(self):
        datos = {'nuevo': 'otro'}
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.admin)
        self.assertEqual(csrf.post(self.url, datos).status_code, 403)
        self.client.force_login(self.staff)
        self.assertNotContains(self.client.get(reverse('home'), follow=True), self.url)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url, datos).status_code, 403)
        self.client.logout()
        for response in (self.client.get(self.url), self.client.post(self.url, datos)):
            self.assertRedirects(response, f'{reverse("login")}?next={self.url}')
        self.assertEqual(modelos_disponibles(), ['inicial'])

    def test_seleccion_solo_para_nuevas_solicitudes(self):
        anterior = self.corrida(1, 'inicial')
        self.assertContains(self.client.get(reverse('home')), self.url, count=2)
        self.assertContains(self.client.get(self.url), 'Modelo y consumo')
        for datos in ({}, {'nuevo': 'a b'}, {'nuevo': 'vectores'}, {'modelo': 'inventado'},
                      {'modelo': 'inicial', 'nuevo': 'otro'}):
            self.assertContains(self.client.post(self.url, datos), 'errorlist')
            self.assertEqual(modelos_disponibles(), ['inicial'])
        self.assertRedirects(self.client.post(self.url, {'nuevo': 'demo/id'}), self.url)
        self.assertEqual(modelo_actual(), 'demo/id')
        anterior.refresh_from_db()
        self.assertEqual((anterior.modelo_investigacion, anterior.estado), ('inicial', 'ejecutando'))
        self.assertContains(self.client.get(self.url), 'value="demo/id"')
        self.assertRedirects(self.client.post(self.url, {'modelo': 'inicial'}), self.url)
        self.assertEqual(modelo_actual(), 'inicial')

    def test_intentos_versiones_y_monedas(self):
        a = self.corrida(1, 'base', intentos=2)
        b = self.corrida(2, 'refinado', 'mejoras')
        for run, numero, moneda in [(a, 1, 'COP'), (a, 2, 'COP'), (b, 1, 'USD')]:
            IntentoCosto.objects.create(
                empresa=self.empresa, ejecucion=run, intento=numero, costo_api=7,
                estimado=moneda == 'COP', moneda=moneda, tokens_entrada=10, tokens_salida=3,
                tokens_totales=13, duracion_ms=45, parcial=False,
            )
        response = self.client.get(self.url)
        for label in ('Sol', 'Pan', 'Entrada: 30', 'Salida: 9', 'Total: 39', '135 ms',
                      '14.00 COP', '7.00 USD', 'estimación de ARANEA', 'Versión 1',
                      'Versión 2', 'base', 'refinado', 'Mejoras'):
            self.assertContains(response, label)
        for label in ('privado', 'reservado', 'Datos parciales'):
            self.assertNotContains(response, label)

    def test_mediciones_incompletas_y_relaciones_inconsistentes(self):
        self.corrida(1)
        parcial = self.corrida(2, 'actual')
        IntentoCosto.objects.create(empresa=self.empresa, ejecucion=parcial, intento=1,
                                    tokens_totales=55, parcial=True)
        self.corrida(3, 'excluido', 'atributos')
        otra = self.admin.empresa
        Version.objects.filter(pk=self.corrida(4, 'excluido').version_id).update(empresa=otra)
        EjecucionAnalisis.objects.filter(pk=self.corrida(5, 'excluido').pk).update(empresa=otra)
        costo = IntentoCosto.objects.create(empresa=self.empresa, ejecucion=self.corrida(6),
                                            intento=1, costo_api=999)
        IntentoCosto.objects.filter(pk=costo.pk).update(empresa=otra)
        response = self.client.get(self.url)
        for label in ('Datos parciales', 'Modelo no registrado', 'Total: 55', 'Entrada: —',
                      'Salida: —', 'Tiempo: —', 'Coste API: —'):
            self.assertContains(response, label)
        for label in ('excluido', '999.00'):
            self.assertNotContains(response, label)

    def test_paginacion(self):
        Producto.objects.bulk_create([Producto(empresa=self.empresa, nombre='Otro') for _ in range(30)])
        response = self.client.get(self.url)
        self.assertContains(response, 'Sin mediciones', count=30)
        self.assertNotContains(response, '>Pan<')
        self.assertContains(self.client.get(self.url, {'pagina': 2}), '>Pan<')
