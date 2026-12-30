"""Regression tests for role-specific home destinations and company categories."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cuentas.models import Empresa
from productos.models import Producto

Usuario = get_user_model()


class HomeTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(
            nombre="Empresa Alfa", categoria="Categoría general"
        )
        self.user = Usuario.objects.create_user(
            username="alfa", password="secreto-1", empresa=self.empresa
        )
        self.client.force_login(self.user)

    def test_public_home_explains_product_analysis_and_links_to_login(self):
        self.client.logout()
        response = self.client.get(reverse("home"))

        self.assertNotContains(response, reverse("producto_seguimiento"))
        self.assertContains(response, "Para productores de alimentos")
        main = response.content.decode().split("<main", 1)[1]
        self.assertIn(f'href="{reverse("login")}"', main)
        self.assertIn("Iniciar sesión", main)
        for route in ("review_queue", "cribado_mesa", "ontologia_taller"):
            self.assertNotContains(response, reverse(route))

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

        response = self.client.get(reverse("home"), follow=True)

        self.assertRedirects(response, reverse("producto_list"))
        self.assertContains(response, "Empresa Alfa")
        self.assertContains(response, "Lacteos · Frutos", count=1)
        self.assertNotContains(response, "Cosméticos")

    def test_home_without_products_falls_back_to_the_company_category(self):
        response = self.client.get(reverse("home"), follow=True)

        self.assertRedirects(response, reverse("producto_list"))
        self.assertContains(response, "Empresa Alfa")
        self.assertContains(response, "Categoría general")

    def test_home_for_staff_without_superuser_status_is_the_product_list(self):
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        response = self.client.get(reverse("home"), follow=True)

        self.assertRedirects(response, reverse("producto_list"))
        for route in ("review_queue", "cribado_mesa", "ontologia_taller"):
            self.assertNotContains(response, reverse(route))

    def test_home_for_superuser_offers_admin_tasks_without_products(self):
        admin = Usuario.objects.create_superuser(
            username="admin", password="secreto-2", empresa=self.empresa
        )
        self.client.force_login(admin)
        response = self.client.get(reverse("home"))

        self.assertContains(response, '<h1 id="home-title">Administración</h1>')
        main = response.content.decode().split("<main", 1)[1]
        for route in ("review_queue", "cribado_mesa", "ontologia_taller"):
            self.assertIn(f'href="{reverse(route)}"', main)
        self.assertIn(f'href="{reverse("producto_seguimiento")}"', main)
        self.assertIn("Seguimiento de productos", main)
        # /informes/productos/ contains /productos/ but is not a customer link.
        tracking = f'href="{reverse("producto_seguimiento")}"'
        self.assertContains(response, tracking, count=2)
        self.assertNotIn(reverse("producto_list"), response.content.decode().replace(tracking, ""))
        self.assertNotContains(response, "Categoría general")
        self.assertNotContains(response, "Bienvenido")
        self.assertIn("informes generados tras el análisis", main)
        self.assertIn("Los productos en borrador no aparecen aquí", main)
        self.assertNotIn(reverse("login"), main)
