"""View-level tests for the product, formula and process screens (spec S3).

Rules under test: the product list shows only the company's own products;
a user of company B gets 404 on every URL of company A; anonymous users
are redirected to the login page; creating a product also creates its
first draft version in the same transaction; an invalid form re-renders
with errors and saves nothing; move up / move down keep the step
positions consecutive; a maquila step with a missing parameter is shown
as pending on the draft page.
"""

from datetime import date

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from cuentas.models import Empresa
from productos.models import Ingrediente, Operacion, Parametro, Producto, Version

Usuario = get_user_model()


class ScreensTestCase(TestCase):
    """Two companies with one user each and a full record chain owned by A."""

    def setUp(self):
        self.empresa_a = Empresa.objects.create(
            nombre="Empresa Alfa", categoria="alimentaria"
        )
        self.empresa_b = Empresa.objects.create(
            nombre="Empresa Beta", categoria="bebidas"
        )
        self.user_a = Usuario.objects.create_user(
            username="alfa", password="secreto-1", empresa=self.empresa_a
        )
        self.user_b = Usuario.objects.create_user(
            username="beta", password="secreto-2", empresa=self.empresa_b
        )
        self.producto_a = Producto.objects.create(
            nombre="Chocolate 70%", categoria="alimento",
            objetivo="tienda propia", empresa=self.empresa_a,
        )
        self.version_a = Version.objects.create(
            numero=1, fecha=date.today(),
            producto=self.producto_a, empresa=self.empresa_a,
        )
        self.ingrediente_a = Ingrediente.objects.create(
            nombre="Cacao", cantidad=70, unidad="g",
            version=self.version_a, empresa=self.empresa_a,
        )
        self.operacion_a = Operacion.objects.create(
            tipo="Tostado", orden=1, version=self.version_a, empresa=self.empresa_a
        )
        self.parametro_a = Parametro.objects.create(
            nombre="Temperatura", unidad="C", valor="150",
            operacion=self.operacion_a, empresa=self.empresa_a,
        )
        self.producto_b = Producto.objects.create(
            nombre="Jugo de mora", categoria="bebida",
            objetivo="supermercado", empresa=self.empresa_b,
        )
        Version.objects.create(
            numero=1, fecha=date.today(),
            producto=self.producto_b, empresa=self.empresa_b,
        )
        self.client.force_login(self.user_a)
        self.other_client = Client()
        self.other_client.force_login(self.user_b)


class ProductListTests(ScreensTestCase):
    """The list shows the company's products and links to their drafts."""

    def test_list_shows_only_the_company_products(self):
        response = self.client.get(reverse("producto_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Chocolate 70%")
        self.assertNotContains(response, "Jugo de mora")
        other = self.other_client.get(reverse("producto_list"))
        self.assertContains(other, "Jugo de mora")
        self.assertNotContains(other, "Chocolate 70%")

    def test_list_links_each_product_to_its_draft_page(self):
        response = self.client.get(reverse("producto_list"))
        self.assertContains(
            response, reverse("version_detail", args=[self.producto_a.pk])
        )

    def test_home_links_to_the_product_list_for_logged_in_users(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, reverse("producto_list"))


class AnonymousAccessTests(ScreensTestCase):
    """Anonymous users are redirected to the login page on every URL."""

    def test_anonymous_users_are_redirected_to_login(self):
        anonymous = Client()
        urls = [
            reverse("producto_list"),
            reverse("producto_create"),
            reverse("version_detail", args=[self.producto_a.pk]),
            reverse("producto_edit", args=[self.producto_a.pk]),
            reverse("ingrediente_create", args=[self.producto_a.pk]),
            reverse("operacion_create", args=[self.producto_a.pk]),
            reverse("operacion_move", args=[self.operacion_a.pk, "up"]),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = anonymous.get(url)
                self.assertRedirects(response, f"/accounts/login/?next={url}")


class TenantIsolationTests(ScreensTestCase):
    """Company B gets 404 on every URL of company A."""

    def test_company_b_gets_404_on_company_a_urls(self):
        urls = {
            "view draft": reverse("version_detail", args=[self.producto_a.pk]),
            "edit product": reverse("producto_edit", args=[self.producto_a.pk]),
            "add ingredient": reverse(
                "ingrediente_create", args=[self.producto_a.pk]
            ),
            "edit ingredient": reverse(
                "ingrediente_edit", args=[self.ingrediente_a.pk]
            ),
            "remove ingredient": reverse(
                "ingrediente_delete", args=[self.ingrediente_a.pk]
            ),
            "add step": reverse("operacion_create", args=[self.producto_a.pk]),
            "edit step": reverse("operacion_edit", args=[self.operacion_a.pk]),
            "remove step": reverse("operacion_delete", args=[self.operacion_a.pk]),
            "move step": reverse("operacion_move", args=[self.operacion_a.pk, "up"]),
            "add parameter": reverse(
                "parametro_create", args=[self.operacion_a.pk]
            ),
            "edit parameter": reverse("parametro_edit", args=[self.parametro_a.pk]),
            "delete parameter": reverse(
                "parametro_delete", args=[self.parametro_a.pk]
            ),
        }
        for name, url in urls.items():
            with self.subTest(name=name):
                # A GET on a POST-only URL is refused (405) before any lookup,
                # so it reveals nothing about the record; every other URL
                # is a 404 for company B.
                self.assertIn(self.other_client.get(url).status_code, (404, 405))
                self.assertEqual(self.other_client.post(url, {}).status_code, 404)
                self.assertIn(self.client.get(url).status_code, (200, 302, 405))


class ProductoCreateTests(ScreensTestCase):
    """Creating a product creates its first draft version; invalid input
    re-renders the form with errors and saves nothing."""

    def test_create_product_creates_its_draft_version(self):
        before = Version.objects.count()
        response = self.client.post(
            reverse("producto_create"),
            {"nombre": "Arequipe", "categoria": "dulce", "objetivo": "ferias"},
        )
        producto = Producto.objects.for_user(self.user_a).get(nombre="Arequipe")
        self.assertRedirects(
            response, reverse("version_detail", args=[producto.pk])
        )
        version = producto.versiones.get()
        self.assertEqual(version.numero, 1)
        self.assertEqual(version.estado, Version.Estado.BORRADOR)
        self.assertEqual(version.fecha, date.today())
        self.assertEqual(version.empresa, self.empresa_a)
        self.assertEqual(Version.objects.count(), before + 1)

    def test_invalid_create_form_renders_errors_and_saves_nothing(self):
        productos_before = Producto.objects.count()
        response = self.client.post(reverse("producto_create"), {"nombre": ""})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This field is required")
        self.assertEqual(Producto.objects.count(), productos_before)

    def test_invalid_ingredient_form_renders_errors_and_saves_nothing(self):
        ingredientes_before = Ingrediente.objects.count()
        response = self.client.post(
            reverse("ingrediente_create", args=[self.producto_a.pk]),
            {"nombre": "", "cantidad": "5"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This field is required")
        self.assertEqual(Ingrediente.objects.count(), ingredientes_before)


class ProductoEditTests(ScreensTestCase):
    """Editing a product updates its fields and redirects back."""

    def test_edit_product_updates_fields(self):
        response = self.client.post(
            reverse("producto_edit", args=[self.producto_a.pk]),
            {
                "nombre": "Chocolate 85%",
                "categoria": "alimento",
                "objetivo": "exportacion",
            },
        )
        self.assertRedirects(
            response, reverse("version_detail", args=[self.producto_a.pk])
        )
        self.producto_a.refresh_from_db()
        self.assertEqual(self.producto_a.nombre, "Chocolate 85%")
        self.assertEqual(self.producto_a.objetivo, "exportacion")
        self.assertEqual(self.producto_a.empresa, self.empresa_a)


class DraftPageTests(ScreensTestCase):
    """The draft page lists ingredients, steps and parameters."""

    def test_draft_page_shows_the_formula_and_process(self):
        response = self.client.get(
            reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Cacao")
        self.assertContains(response, "Tostado")
        self.assertContains(response, "Temperatura")
        self.assertContains(
            response, reverse("producto_edit", args=[self.producto_a.pk])
        )

    def test_htmx_requests_receive_the_draft_fragment(self):
        response = self.client.get(
            reverse("version_detail", args=[self.producto_a.pk]),
            headers={"HX-Request": "true"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="draft"')
        self.assertNotContains(response, "<!DOCTYPE html>")


class IngredienteTests(ScreensTestCase):
    """Ingredients can be added, edited and removed on the draft page."""

    def test_add_ingredient(self):
        response = self.client.post(
            reverse("ingrediente_create", args=[self.producto_a.pk]),
            {
                "nombre": "Azucar",
                "cantidad": "30",
                "unidad": "g",
                "proveedor": "Comercial MX",
                "es_de_maquila": "on",
            },
        )
        self.assertRedirects(
            response, reverse("version_detail", args=[self.producto_a.pk])
        )
        ingrediente = Ingrediente.objects.for_user(self.user_a).get(nombre="Azucar")
        self.assertEqual(ingrediente.version, self.version_a)
        self.assertEqual(ingrediente.empresa, self.empresa_a)
        self.assertTrue(ingrediente.es_de_maquila)

    def test_edit_ingredient(self):
        response = self.client.post(
            reverse("ingrediente_edit", args=[self.ingrediente_a.pk]),
            {"nombre": "Cacao organico", "cantidad": "70", "unidad": "g"},
        )
        self.assertRedirects(
            response, reverse("version_detail", args=[self.producto_a.pk])
        )
        self.ingrediente_a.refresh_from_db()
        self.assertEqual(self.ingrediente_a.nombre, "Cacao organico")
        self.assertEqual(self.ingrediente_a.cantidad, 70)

    def test_remove_ingredient(self):
        response = self.client.post(
            reverse("ingrediente_delete", args=[self.ingrediente_a.pk])
        )
        self.assertRedirects(
            response, reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertFalse(
            Ingrediente.objects.filter(pk=self.ingrediente_a.pk).exists()
        )


class OperacionTests(ScreensTestCase):
    """Steps can be added, edited and removed; new steps append at the end."""

    def test_add_step_appends_at_the_end(self):
        response = self.client.post(
            reverse("operacion_create", args=[self.producto_a.pk]),
            {"tipo": "Envasado", "ejecutada_por_tercero": "on"},
        )
        self.assertRedirects(
            response, reverse("version_detail", args=[self.producto_a.pk])
        )
        operacion = Operacion.objects.for_user(self.user_a).get(tipo="Envasado")
        self.assertEqual(operacion.orden, 2)
        self.assertEqual(operacion.version, self.version_a)
        self.assertEqual(operacion.empresa, self.empresa_a)
        self.assertTrue(operacion.ejecutada_por_tercero)

    def test_edit_step(self):
        response = self.client.post(
            reverse("operacion_edit", args=[self.operacion_a.pk]),
            {"tipo": "Tostado suave", "datos_aproximados": "on"},
        )
        self.assertRedirects(
            response, reverse("version_detail", args=[self.producto_a.pk])
        )
        self.operacion_a.refresh_from_db()
        self.assertEqual(self.operacion_a.tipo, "Tostado suave")
        self.assertTrue(self.operacion_a.datos_aproximados)
        self.assertEqual(self.operacion_a.orden, 1)

    def test_remove_step_keeps_positions_consecutive(self):
        self.client.post(
            reverse("operacion_create", args=[self.producto_a.pk]), {"tipo": "Envasado"}
        )
        response = self.client.post(
            reverse("operacion_delete", args=[self.operacion_a.pk])
        )
        self.assertRedirects(
            response, reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertFalse(
            Operacion.objects.filter(pk=self.operacion_a.pk).exists()
        )
        self.assertEqual(
            list(self.version_a.operaciones.values_list("orden", flat=True)), [1]
        )


class OperacionMoveTests(ScreensTestCase):
    """Move up / move down keep the positions consecutive."""

    def _step(self, tipo):
        return Operacion.objects.for_user(self.user_a).get(tipo=tipo)

    def _positions(self):
        return list(
            self.version_a.operaciones.order_by("orden", "pk")
            .values_list("tipo", "orden")
        )

    def test_move_down_keeps_positions_consecutive(self):
        self.client.post(
            reverse("operacion_create", args=[self.producto_a.pk]),
            {"tipo": "Mezclado"},
        )
        self.client.post(
            reverse("operacion_create", args=[self.producto_a.pk]),
            {"tipo": "Embalaje"},
        )
        response = self.client.post(
            reverse("operacion_move", args=[self._step("Mezclado").pk, "down"])
        )
        self.assertRedirects(
            response, reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertEqual(
            self._positions(),
            [("Tostado", 1), ("Embalaje", 2), ("Mezclado", 3)],
        )

    def test_move_up_keeps_positions_consecutive(self):
        self.client.post(
            reverse("operacion_create", args=[self.producto_a.pk]),
            {"tipo": "Mezclado"},
        )
        self.client.post(
            reverse("operacion_create", args=[self.producto_a.pk]),
            {"tipo": "Embalaje"},
        )
        response = self.client.post(
            reverse("operacion_move", args=[self._step("Embalaje").pk, "up"])
        )
        self.assertRedirects(
            response, reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertEqual(
            self._positions(),
            [("Tostado", 1), ("Embalaje", 2), ("Mezclado", 3)],
        )

    def test_move_renumbers_gapped_positions(self):
        Operacion.objects.filter(pk=self.operacion_a.pk).update(orden=10)
        Operacion.objects.create(
            tipo="Mezclado", orden=5, version=self.version_a, empresa=self.empresa_a
        )
        Operacion.objects.create(
            tipo="Embalaje", orden=15, version=self.version_a, empresa=self.empresa_a
        )
        response = self.client.post(
            reverse("operacion_move", args=[self._step("Tostado").pk, "down"])
        )
        self.assertRedirects(
            response, reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertEqual(
            self._positions(),
            [("Mezclado", 1), ("Embalaje", 2), ("Tostado", 3)],
        )

    def test_moving_past_the_end_changes_nothing(self):
        for direction in ("up", "down"):
            with self.subTest(direction=direction):
                response = self.client.post(
                    reverse("operacion_move", args=[self.operacion_a.pk, direction])
                )
                self.assertRedirects(
                    response,
                    reverse("version_detail", args=[self.producto_a.pk]),
                )
                self.assertEqual(self._positions(), [("Tostado", 1)])

    def test_move_rejects_unknown_directions(self):
        response = self.client.post(
            reverse("operacion_move", args=[self.operacion_a.pk, "sideways"])
        )
        self.assertEqual(response.status_code, 404)


class ParametroTests(ScreensTestCase):
    """Parameters can be added, edited and removed on each step."""

    def test_add_parameter(self):
        response = self.client.post(
            reverse("parametro_create", args=[self.operacion_a.pk]),
            {"nombre": "Tiempo", "unidad": "min", "valor": "20", "faltante": "on"},
        )
        self.assertRedirects(
            response, reverse("version_detail", args=[self.producto_a.pk])
        )
        parametro = Parametro.objects.for_user(self.user_a).get(nombre="Tiempo")
        self.assertEqual(parametro.operacion, self.operacion_a)
        self.assertEqual(parametro.empresa, self.empresa_a)
        self.assertTrue(parametro.faltante)

    def test_edit_parameter(self):
        response = self.client.post(
            reverse("parametro_edit", args=[self.parametro_a.pk]),
            {"nombre": "Temperatura", "unidad": "C", "valor": "160"},
        )
        self.assertRedirects(
            response, reverse("version_detail", args=[self.producto_a.pk])
        )
        self.parametro_a.refresh_from_db()
        self.assertEqual(self.parametro_a.valor, "160")
        self.assertFalse(self.parametro_a.faltante)

    def test_remove_parameter(self):
        response = self.client.post(
            reverse("parametro_delete", args=[self.parametro_a.pk])
        )
        self.assertRedirects(
            response, reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertFalse(
            Parametro.objects.filter(pk=self.parametro_a.pk).exists()
        )


class PendingStepTests(ScreensTestCase):
    """A maquila step with a missing parameter is shown as pending."""

    def test_maquila_step_with_missing_parameter_is_pending(self):
        Operacion.objects.filter(pk=self.operacion_a.pk).update(
            ejecutada_por_tercero=True
        )
        Parametro.objects.filter(pk=self.parametro_a.pk).update(faltante=True)
        response = self.client.get(
            reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertContains(response, "Pending")

    def test_step_without_maquila_is_not_pending(self):
        Parametro.objects.filter(pk=self.parametro_a.pk).update(faltante=True)
        response = self.client.get(
            reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertNotContains(response, "Pending")
