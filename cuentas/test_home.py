"""Regression tests for the product categories shown on the home page."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cuentas.models import Empresa
from productos.models import Producto

Usuario = get_user_model()


class HomeProductCategoryTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(
            nombre="Empresa Alfa", categoria="Categoría general"
        )
        self.user = Usuario.objects.create_user(
            username="alfa", password="secreto-1", empresa=self.empresa
        )
        self.client.force_login(self.user)

    def test_home_shows_distinct_product_categories_for_the_company(self):
        for nombre, categoria in (
            ("Yogur", "Lacteos"),
            ("Queso", "Lacteos"),
            ("Mermelada", "Frutos"),
        ):
            Producto.objects.create(
                nombre=nombre,
                categoria=categoria,
                objetivo="venta",
                empresa=self.empresa,
            )
        otra_empresa = Empresa.objects.create(nombre="Empresa Beta")
        Producto.objects.create(
            nombre="Crema",
            categoria="Cosméticos",
            objetivo="venta",
            empresa=otra_empresa,
        )

        response = self.client.get(reverse("home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Bienvenido, Empresa Alfa")
        self.assertContains(response, "Lacteos · Frutos", count=1)
        self.assertNotContains(response, "Cosméticos")

    def test_home_without_products_falls_back_to_the_company_category(self):
        response = self.client.get(reverse("home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Bienvenido, Empresa Alfa")
        self.assertContains(response, "Categoría general")
