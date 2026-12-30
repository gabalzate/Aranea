import re
from datetime import date

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from cuentas.models import Empresa
from ontologia.models import TipoOperacion
from productos.models import Operacion, Producto, Version


class TipoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.empresa = Empresa.objects.create(nombre="A")
        cls.user = get_user_model().objects.create_user(username="a", empresa=cls.empresa)
        cls.other = get_user_model().objects.create_user(
            username="b", empresa=Empresa.objects.create(nombre="B")
        )
        producto = Producto.objects.create(nombre="Pan", empresa=cls.empresa)
        cls.version = Version.objects.create(
            producto=producto, numero=1, fecha=date.today(), empresa=cls.empresa
        )
        cls.page = reverse("version_detail", args=[producto.pk])
        cls.add = reverse("operacion_create", args=[producto.pk])
        for nombre in ("Horneado", "Mezclado/recubrimiento", "Secado a baja temperatura", "Infusión"):
            TipoOperacion.objects.create(nombre=nombre, efectos_esperados="interno")

    def setUp(self):
        self.client.force_login(self.user)

    def offer(self, description="Horneo el pan"):
        response = self.client.post(self.add, {
            "descripcion": description, "ejecutada_por_tercero": "on", "datos_aproximados": "on",
        }, follow=True)
        self.assertContains(response, "Confirmar tipo")
        self.assertContains(response, "Elegir otro tipo")
        self.step = Operacion.objects.get(version=self.version)
        self.assertEqual(self.step.tipo, "")
        self.confirm = reverse("operacion_confirmar_tipo", args=[self.step.pk])
        self.assertContains(response, f'hx-post="{self.confirm}"')
        token = re.search(r'name="oferta" value="([^"]+)"', response.content.decode())[1]
        return {"oferta": token}

    def test_confirm_fragment_and_correct(self):
        data = self.offer()
        response = self.client.post(self.confirm, data, HTTP_HX_REQUEST="true", follow=True)
        self.assertContains(response, 'id="draft"')
        self.assertNotContains(response, "<!DOCTYPE")
        self.assertContains(response, "Tipo confirmado: Horneado")
        self.assertContains(response, "Paso 1: Horneado")
        self.assertNotContains(response, "Confirmar tipo")
        self.step.refresh_from_db()
        self.assertEqual(self.step.tipo, "Horneado")
        self.assertEqual(self.step.descripcion, "Horneo el pan")
        self.assertTrue(self.step.datos_aproximados and self.step.ejecutada_por_tercero)
        edit = reverse("operacion_edit", args=[self.step.pk])
        for path in (self.page, edit):
            page = self.client.get(path)
            self.assertContains(page, 'list="tipos-operacion"')
            self.assertContains(page, '<option value="Horneado">')
            self.assertNotContains(page, "interno")
        self.assertRedirects(self.client.post(edit, {
            "tipo": "Tipo propio", "descripcion": self.step.descripcion,
        }), self.page)
        self.client.post(self.confirm, data)
        self.step.refresh_from_db()
        self.assertEqual(self.step.tipo, "Tipo propio")

    def test_example_and_plain_post(self):
        data = self.offer("Mezclo los ingredientes")
        self.assertRedirects(self.client.post(self.confirm, data), self.page)
        self.step.refresh_from_db()
        self.assertEqual(self.step.tipo, "Mezclado/recubrimiento")

    def test_catalog_evidence(self):
        for description, expected in (
            ("INFUSION de té", "Infusión"),
            ("Secado a baja temperatura", "Secado a baja temperatura"),
            ("Seco el pan", None), ("No horneo", None), ("Prehorneado", None),
            ("Envaso la mezcla", None), ("Mezclo y horneo", None),
            ("", None),
        ):
            with self.subTest(description=description):
                page = self.client.post(self.add, {"descripcion": description}, follow=True)
                step = Operacion.objects.get(version=self.version)
                self.assertEqual(step.tipo, "")
                if expected:
                    self.assertContains(page, f"Tipo sugerido: {expected}")
                else:
                    self.assertNotContains(page, "Confirmar tipo")
                    self.assertContains(page, "Sin sugerencia clara")
                    self.assertContains(page, "Elegir tipo")
                self.client.post(reverse("operacion_delete", args=[step.pk]))

    def test_reject_invalid_and_stale(self):
        data = self.offer()
        self.assertEqual(self.client.get(self.confirm).status_code, 405)
        self.assertEqual(Client().post(self.confirm, data).status_code, 302)
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(self.confirm, data).status_code, 404)
        self.client.force_login(self.user)
        for invalid in ({}, {"oferta": data["oferta"] + "x"}):
            self.client.post(self.confirm, invalid)
        self.step.refresh_from_db()
        self.assertEqual(self.step.tipo, "")
        self.client.post(reverse("operacion_edit", args=[self.step.pk]), {"descripcion": "Horneo pan"})
        self.assertContains(self.client.post(self.confirm, data, follow=True), "No se guardó el tipo")
        self.step.refresh_from_db()
        self.assertEqual(self.step.tipo, "")

    def test_superseded_version(self):
        data = self.offer()
        Version.objects.create(
            producto=self.version.producto, numero=2, fecha=date.today(), empresa=self.empresa
        )
        self.client.post(self.confirm, data)
        self.step.refresh_from_db()
        self.assertEqual(self.step.tipo, "")

    def test_competing_catalog_labels_invalidate_offer(self):
        data = self.offer("Mezclo el cacao")
        TipoOperacion.objects.create(nombre="Mezclado")
        page = self.client.post(self.confirm, data, follow=True)
        self.assertNotContains(page, "Confirmar tipo")
        self.step.refresh_from_db()
        self.assertEqual(self.step.tipo, "")

    def test_frozen(self):
        data = self.offer()
        self.version.estado = Version.Estado.CONGELADA
        self.version.save()
        page = self.client.post(self.confirm, data, follow=True)
        self.assertNotContains(page, "Confirmar tipo")
        self.step.refresh_from_db()
        self.assertEqual(self.step.tipo, "")
