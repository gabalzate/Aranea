from datetime import date

from django.test import Client
from django.urls import reverse

from composicion.models import ContenidoCompuesto
from cuentas.models import Empresa
from informes.models import EjecucionAnalisis
from ontologia.models import Compuesto
from productos.models import Ingrediente, Operacion, Parametro, Producto, Version
from productos.test_views import ScreensTestCase


class VersionesTests(ScreensTestCase):
    def setUp(self):
        super().setUp()
        self.version_a.estado = Version.Estado.CONGELADA
        self.version_a.save()
        self.diagnostico = EjecucionAnalisis.objects.create(
            empresa=self.empresa_a, version=self.version_a
        )
        self.detalle = reverse("version_detail", args=[self.producto_a.pk])
        self.ids = [self.producto_a.pk, self.version_a.pk]

    def test_modificar_desde_formula_y_proceso(self):
        pagina = self.client.get(self.detalle)
        self.assertContains(pagina, "Modificar fórmula y proceso")
        self.assertContains(pagina, "nuevo borrador")
        url = reverse("version_modificar", args=self.ids)
        self.assertContains(pagina, f'action="{url}"')
        self.assertRedirects(self.client.post(url), self.detalle)
        pagina = self.client.get(self.detalle)
        self.assertContains(pagina, "Versión borrador 2")
        self.assertContains(pagina, "Editar paso")
        self.assertNotContains(pagina, "Modificar fórmula y proceso")
        self.assertNotContains(pagina, "Ver estado del análisis")
        self.assertContains(pagina, reverse("version_historial", args=self.ids))
        self.assertContains(pagina, reverse("version_compare", args=[self.producto_a.pk]))

    def test_copia_independiente_de_los_insumos(self):
        ingrediente = Ingrediente.objects.create(
            empresa=self.empresa_a, version=self.version_a, nombre="Miel",
            proveedor="Local", es_de_maquila=True,
        )
        contenido = ContenidoCompuesto.objects.create(
            empresa=self.empresa_a, ingrediente=ingrediente,
            compuesto=Compuesto.objects.create(nombre="Glucosa"),
            fraccion="0.250000", procedencia="estimada", supuestos="Referencia",
        )
        paso = Operacion.objects.create(
            empresa=self.empresa_a, version=self.version_a, orden=2,
            descripcion="Agrego miel", ejecutada_por_tercero=True, datos_aproximados=True,
        )
        Parametro.objects.create(
            empresa=self.empresa_a, operacion=paso, nombre="Tiempo", unidad="min", faltante=True,
        )
        self.client.post(reverse("version_modificar", args=self.ids))
        copia = self.producto_a.versiones.get(numero=2)
        self.assertEqual(copia.version_origen, self.version_a)
        self.assertEqual(copia.fecha, date.today())
        self.assertEqual(copia.estado, Version.Estado.BORRADOR)
        self.assertFalse(copia.ejecuciones_analisis.exists())
        cacao, miel = copia.ingredientes.order_by("pk")
        self.assertEqual((cacao.nombre, cacao.cantidad, cacao.unidad), ("Cacao", 70, "g"))
        self.assertTrue(miel.es_de_maquila)
        self.assertIsNone(miel.cantidad)
        self.assertEqual(miel.proveedor, "Local")
        nuevo = miel.contenidos_compuestos.get()
        self.assertNotEqual(nuevo, contenido)
        self.assertEqual(nuevo.compuesto, contenido.compuesto)
        self.assertEqual(nuevo.fraccion, 0.25)
        self.assertEqual((nuevo.procedencia, nuevo.supuestos), ("estimada", "Referencia"))
        primero, segundo = copia.operaciones.order_by("orden")
        self.assertEqual(primero.parametros.get().valor, "150")
        self.assertTrue(segundo.ejecutada_por_tercero and segundo.datos_aproximados)
        self.assertEqual((segundo.orden, segundo.tipo, segundo.descripcion), (2, "", "Agrego miel"))
        tiempo = segundo.parametros.get()
        self.assertEqual((tiempo.nombre, tiempo.unidad, tiempo.valor), ("Tiempo", "min", None))
        self.assertTrue(tiempo.faltante)

    def test_historial_despues_de_editar(self):
        otra = EjecucionAnalisis.objects.create(
            empresa=self.empresa_a, version=self.version_a, tipo="composicion"
        )
        self.client.post(reverse("version_modificar", args=self.ids))
        paso = self.producto_a.versiones.get(numero=2).operaciones.get()
        self.assertRedirects(self.client.post(
            reverse("operacion_edit", args=[paso.pk]),
            {"descripcion": "Tuesto menos", "tipo": "Tostado"},
        ), self.detalle)
        self.assertRedirects(self.client.post(
            reverse("parametro_edit", args=[paso.parametros.get().pk]),
            {"nombre": "Temperatura", "unidad": "C", "valor": "125"},
        ), self.detalle)
        actual = self.client.get(self.detalle)
        self.assertContains(actual, "Tuesto menos")
        self.assertContains(actual, "125")
        anterior = self.client.get(reverse("version_historial", args=self.ids))
        for texto in ("Cacao", "Tostado", "Temperatura", "150", self.detalle,
                      reverse("ejecucion_detail", args=[self.diagnostico.pk])):
            self.assertContains(anterior, texto)
        self.assertNotContains(anterior, reverse("ejecucion_detail", args=[otra.pk]))
        self.assertNotContains(anterior, "Tuesto menos")
        self.assertNotContains(anterior, "Editar paso")
        self.assertNotContains(anterior, "Modificar fórmula y proceso")
        self.version_a.refresh_from_db()
        self.assertEqual(self.version_a.estado, Version.Estado.CONGELADA)
        self.assertEqual(self.version_a.ejecuciones_analisis.get(tipo="diagnostico"), self.diagnostico)

    def test_repetir_incluso_con_sucesora_congelada(self):
        url = reverse("version_modificar", args=self.ids)
        self.client.post(url)
        copia = self.producto_a.versiones.get(numero=2)
        for estado in (Version.Estado.BORRADOR, Version.Estado.CONGELADA):
            copia.estado = estado
            copia.save()
            self.assertRedirects(self.client.post(url), self.detalle)
            self.assertEqual(self.producto_a.versiones.count(), 2)
            self.assertEqual(copia.operaciones.count(), 1)

    def test_fallo_de_aislamiento_revierte_la_copia_entera(self):
        # Simulate a legacy record whose tenant disagrees with its parent.
        otra = Empresa.objects.create(nombre="Otra empresa")
        Parametro.objects.filter(operacion__version=self.version_a).update(empresa=otra)
        respuesta = self.client.post(reverse("version_modificar", args=self.ids))
        self.assertEqual(respuesta.status_code, 404)
        self.assertEqual(self.producto_a.versiones.count(), 1)
        self.assertEqual(Ingrediente.objects.filter(version__producto=self.producto_a).count(), 1)
        self.assertEqual(Operacion.objects.filter(version__producto=self.producto_a).count(), 1)

    def test_acceso_y_origen(self):
        historial = reverse("version_historial", args=self.ids)
        self.assertEqual(self.client.post(historial).status_code, 405)
        url = reverse("version_modificar", args=self.ids)
        self.assertEqual(self.client.get(url).status_code, 405)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.user_a)
        self.assertEqual(csrf.post(url).status_code, 403)
        otro = Producto.objects.create(empresa=self.empresa_a, nombre="Otro")
        for nombre, metodo in [("version_modificar", "post"), ("version_historial", "get")]:
            ruta = reverse(nombre, args=self.ids)
            self.assertEqual(getattr(self.other_client, metodo)(ruta).status_code, 404)
            cruzada = reverse(nombre, args=[otro.pk, self.version_a.pk])
            self.assertEqual(getattr(self.client, metodo)(cruzada).status_code, 404)
        self.version_a.estado = Version.Estado.BORRADOR
        self.version_a.save()
        self.assertRedirects(self.client.post(url), self.detalle)
        self.assertEqual(self.producto_a.versiones.count(), 1)
