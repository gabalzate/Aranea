"""Regression tests for evidence-sheet navigation from product pages."""

from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cuentas.models import Empresa
from evidencia.models import FichaEvidencia
from informes.models import EjecucionAnalisis, RevisionInforme
from productos.models import Producto, Version

Usuario = get_user_model()


class ProductFichaNavigationTests(TestCase):
    def setUp(self):
        self.empresa_a = Empresa.objects.create(nombre="Empresa Alfa")
        self.empresa_b = Empresa.objects.create(nombre="Empresa Beta")
        self.user_a = Usuario.objects.create_user(
            username="alfa", password="secreto-1", empresa=self.empresa_a
        )
        self.user_b = Usuario.objects.create_user(
            username="beta", password="secreto-2", empresa=self.empresa_b
        )
        self.producto_a = self.create_product(self.empresa_a, "Producto A")
        self.producto_b = self.create_product(self.empresa_b, "Producto B")
        ejecucion = EjecucionAnalisis.objects.create(
            empresa=self.empresa_a,
            version=self.producto_a.versiones.get(),
            estado=EjecucionAnalisis.Estado.COMPLETADA,
        )
        revision = RevisionInforme.objects.create(
            empresa=self.empresa_a,
            ejecucion=ejecucion,
            estado=RevisionInforme.Estado.PUBLICADA,
        )
        self.ficha = FichaEvidencia.objects.create(
            empresa=self.empresa_a,
            revision=revision,
            estado=FichaEvidencia.Estado.APROBADA_VIGENTE,
        )
        self.ficha_url = reverse("ficha_evidencia_download", args=[self.ficha.pk])

    @staticmethod
    def create_product(empresa, nombre):
        producto = Producto.objects.create(
            nombre=nombre,
            categoria="Lacteos",
            objetivo="venta",
            empresa=empresa,
        )
        Version.objects.create(
            numero=1,
            fecha=date.today(),
            producto=producto,
            empresa=empresa,
        )
        return producto

    def product_urls(self, producto):
        return (
            reverse("producto_list"),
            reverse("version_detail", args=[producto.pk]),
        )

    def test_product_list_and_draft_link_to_the_approved_ficha(self):
        self.client.force_login(self.user_a)

        for url in self.product_urls(self.producto_a):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "Ver ficha de evidencia")
                self.assertContains(response, self.ficha_url)

    def test_product_pages_do_not_link_to_an_unapproved_ficha(self):
        self.ficha.estado = FichaEvidencia.Estado.EN_REVISION
        self.ficha.save(update_fields=["estado"])
        self.client.force_login(self.user_a)

        for url in self.product_urls(self.producto_a):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, "Ver ficha de evidencia")
                self.assertNotContains(response, self.ficha_url)

    def test_company_b_product_pages_do_not_show_company_a_ficha_link(self):
        self.client.force_login(self.user_b)

        for url in self.product_urls(self.producto_b):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, "Ver ficha de evidencia")
                self.assertNotContains(response, self.ficha_url)
