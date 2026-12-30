"""View-level tests for the product, formula and process screens (spec S3).

Rules under test: the product list shows only the company's own products;
a user of company B gets 404 on every URL of company A; anonymous users
are redirected to the login page; creating a product also creates its
first draft version in the same transaction; an invalid form re-renders
with errors and saves nothing; move up / move down keep the step
positions consecutive; a maquila step with a missing parameter is shown
as pending on the draft page. The T4 additions: a Spanish confirmation
message after every successful mutation, a "not saved" line on rejected
forms (also inside the HTMX fragment), a Spanish interface and the
optional step description (spec S7, S8, S9). The T5 additions: the step
type is optional, the form carries a hint and an unclassified step is
marked on the draft page (spec S10).
"""

from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from cuentas.models import Empresa
from informes.pipeline import solicitar_diagnostico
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

    def test_home_redirects_to_the_product_list_for_logged_in_users(self):
        response = self.client.get(reverse("home"))
        self.assertRedirects(response, reverse("producto_list"))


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
        self.assertContains(response, "Este campo es obligatorio")
        self.assertEqual(Producto.objects.count(), productos_before)

    def test_invalid_ingredient_form_renders_errors_and_saves_nothing(self):
        ingredientes_before = Ingrediente.objects.count()
        response = self.client.post(
            reverse("ingrediente_create", args=[self.producto_a.pk]),
            {"nombre": "", "cantidad": "5"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Este campo es obligatorio")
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


class ObjetivoProductoTests(ScreensTestCase):
    def setUp(self):
        super().setUp()
        self.edit = reverse("producto_edit", args=[self.producto_a.pk])
        self.draft = reverse("version_detail", args=[self.producto_a.pk])
        self.data = {"nombre": "Arequipe", "categoria": "dulce"}

    def test_create_only_requests_name_and_category(self):
        url = reverse("producto_create")
        page = self.client.get(url)
        self.assertContains(page, 'name="nombre"')
        self.assertContains(page, 'name="categoria"')
        self.assertNotContains(page, "objetivo")
        for extra in ({}, {"objetivo": "ferias"}):
            with self.subTest(extra=extra):
                response = self.client.post(url, self.data | extra, follow=True)
                self.assertContains(response, "Categoría: dulce</p>")
                self.assertNotContains(response, "Objetivo comercial")

    def test_edit_shows_existing_value_and_optional_hint(self):
        page = self.client.get(self.edit)
        self.assertContains(page, "Objetivo comercial (opcional)")
        self.assertContains(page, "Ejemplo: vender en supermercados locales.")
        self.assertContains(page, 'value="tienda propia"')

    def test_omission_preserves_goal_and_empty_string_clears_it(self):
        expediente = reverse("producto_expediente", args=[self.producto_a.pk])
        for extra, suffix in [
            ({}, " — Objetivo comercial: tienda propia"),
            ({"objetivo": ""}, ""),
        ]:
            response = self.client.post(self.edit, self.data | extra)
            self.assertRedirects(response, self.draft)
            for url in (self.draft, expediente):
                self.assertContains(self.client.get(url), f"Categoría: dulce{suffix}</p>")

    def test_edit_keeps_200_character_limit(self):
        goal = "a" * 200
        response = self.client.post(self.edit, self.data | {"objetivo": goal})
        self.assertRedirects(response, self.draft)
        response = self.client.post(self.edit, self.data | {"objetivo": goal + "x"})
        self.assertContains(response, "200 caracteres")
        self.assertContains(self.client.get(self.edit), f'value="{goal}"')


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

    def test_add_two_steps_to_empty_version_assigns_consecutive_positions(self):
        self.operacion_a.delete()
        url = reverse("operacion_create", args=[self.producto_a.pk])

        self.client.post(url, {"tipo": "Mezclado"})
        self.client.post(url, {"tipo": "Envasado"})

        self.assertEqual(
            list(
                self.version_a.operaciones.order_by("orden", "pk").values_list(
                    "tipo", "orden"
                )
            ),
            [("Mezclado", 1), ("Envasado", 2)],
        )

    def test_add_step_locks_version_and_rolls_back_on_error(self):
        url = reverse("operacion_create", args=[self.producto_a.pk])
        with (
            patch.object(
                Version.objects,
                "select_for_update",
                wraps=Version.objects.select_for_update,
            ) as select_for_update,
            patch.object(
                Version,
                "renumber_operations",
                side_effect=RuntimeError("renumber failed"),
            ),
        ):
            with self.assertRaisesRegex(RuntimeError, "renumber failed"):
                self.client.post(url, {"tipo": "Envasado"})

        select_for_update.assert_called_once_with()
        self.assertFalse(Operacion.objects.filter(tipo="Envasado").exists())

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
        self.assertContains(response, "Pendiente")

    def test_step_without_maquila_is_not_pending(self):
        Parametro.objects.filter(pk=self.parametro_a.pk).update(faltante=True)
        response = self.client.get(
            reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertNotContains(response, "Pendiente")


class ConfirmationMessageTests(ScreensTestCase):
    """Every successful mutation shows a Spanish confirmation (spec S7)."""

    def test_create_product_confirms(self):
        response = self.client.post(
            reverse("producto_create"),
            {"nombre": "Arequipe", "categoria": "dulce", "objetivo": "ferias"},
            follow=True,
        )
        self.assertContains(response, "Producto creado: Arequipe")

    def test_edit_product_confirms(self):
        response = self.client.post(
            reverse("producto_edit", args=[self.producto_a.pk]),
            {
                "nombre": "Chocolate 85%",
                "categoria": "alimento",
                "objetivo": "exportacion",
            },
            follow=True,
        )
        self.assertContains(response, "Producto editado: Chocolate 85%")

    def test_add_ingredient_confirms(self):
        response = self.client.post(
            reverse("ingrediente_create", args=[self.producto_a.pk]),
            {"nombre": "Agua"},
            follow=True,
        )
        self.assertContains(response, "Ingrediente añadido: Agua")

    def test_edit_ingredient_confirms(self):
        response = self.client.post(
            reverse("ingrediente_edit", args=[self.ingrediente_a.pk]),
            {"nombre": "Cacao organico"},
            follow=True,
        )
        self.assertContains(response, "Ingrediente editado: Cacao organico")

    def test_remove_ingredient_confirms(self):
        response = self.client.post(
            reverse("ingrediente_delete", args=[self.ingrediente_a.pk]),
            follow=True,
        )
        self.assertContains(response, "Ingrediente eliminado: Cacao")

    def test_add_step_confirms(self):
        response = self.client.post(
            reverse("operacion_create", args=[self.producto_a.pk]),
            {"tipo": "Envasado"},
            follow=True,
        )
        self.assertContains(response, "Paso añadido: Envasado")

    def test_edit_step_confirms(self):
        response = self.client.post(
            reverse("operacion_edit", args=[self.operacion_a.pk]),
            {"tipo": "Tostado suave"},
            follow=True,
        )
        self.assertContains(response, "Paso editado: Tostado suave")

    def test_remove_step_confirms(self):
        response = self.client.post(
            reverse("operacion_delete", args=[self.operacion_a.pk]),
            follow=True,
        )
        self.assertContains(response, "Paso eliminado: Tostado")

    def test_move_step_confirms(self):
        Operacion.objects.create(
            tipo="Mezclado", orden=2, version=self.version_a, empresa=self.empresa_a
        )
        response = self.client.post(
            reverse("operacion_move", args=[self.operacion_a.pk, "down"]),
            follow=True,
        )
        self.assertContains(response, "Paso movido abajo")
        response = self.client.post(
            reverse("operacion_move", args=[self.operacion_a.pk, "up"]),
            follow=True,
        )
        self.assertContains(response, "Paso movido arriba")

    def test_move_past_the_edge_shows_no_confirmation(self):
        response = self.client.post(
            reverse("operacion_move", args=[self.operacion_a.pk, "up"]),
            follow=True,
        )
        self.assertNotContains(response, "Paso movido")

    def test_add_parameter_confirms(self):
        response = self.client.post(
            reverse("parametro_create", args=[self.operacion_a.pk]),
            {"nombre": "Tiempo", "unidad": "min"},
            follow=True,
        )
        self.assertContains(response, "Parámetro añadido: Tiempo")

    def test_edit_parameter_confirms(self):
        response = self.client.post(
            reverse("parametro_edit", args=[self.parametro_a.pk]),
            {"nombre": "Temperatura", "unidad": "C", "valor": "160"},
            follow=True,
        )
        self.assertContains(response, "Parámetro editado: Temperatura")

    def test_remove_parameter_confirms(self):
        response = self.client.post(
            reverse("parametro_delete", args=[self.parametro_a.pk]),
            follow=True,
        )
        self.assertContains(response, "Parámetro eliminado: Temperatura")


class RejectedFormTests(ScreensTestCase):
    """A rejected form shows a "not saved" line and no success (spec S7)."""

    def test_invalid_product_form_shows_not_saved_line(self):
        response = self.client.post(reverse("producto_create"), {"nombre": ""})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Los datos no se guardaron")
        self.assertNotContains(response, "Producto creado")

    def test_invalid_ingredient_form_shows_not_saved_line(self):
        response = self.client.post(
            reverse("ingrediente_create", args=[self.producto_a.pk]), {"nombre": ""}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Los datos no se guardaron")
        self.assertNotContains(response, "Ingrediente añadido")

    def test_invalid_ingredient_edit_shows_not_saved_line(self):
        response = self.client.post(
            reverse("ingrediente_edit", args=[self.ingrediente_a.pk]), {"nombre": ""}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Los datos no se guardaron")
        self.assertNotContains(response, "Ingrediente editado")

    def test_invalid_ingredient_form_shows_not_saved_line_over_htmx(self):
        response = self.client.post(
            reverse("ingrediente_create", args=[self.producto_a.pk]),
            {"nombre": ""},
            headers={"HX-Request": "true"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Los datos no se guardaron")


class FragmentMessageTests(ScreensTestCase):
    """The HTMX fragment response includes the message (spec S7)."""

    def test_htmx_fragment_includes_the_confirmation(self):
        response = self.client.post(
            reverse("ingrediente_create", args=[self.producto_a.pk]),
            {"nombre": "Agua"},
            headers={"HX-Request": "true"},
            follow=True,
        )
        self.assertContains(response, "Ingrediente añadido: Agua")
        # The fragment replaces #draft only: no full page is served.
        self.assertNotContains(response, "<!DOCTYPE html>")

    def test_full_page_shows_the_confirmation_once(self):
        response = self.client.post(
            reverse("ingrediente_create", args=[self.producto_a.pk]),
            {"nombre": "Agua"},
            follow=True,
        )
        self.assertContains(response, "Ingrediente añadido: Agua")
        self.assertEqual(
            response.content.count("Ingrediente añadido: Agua".encode()), 1
        )


class SpanishInterfaceTests(ScreensTestCase):
    """Labels, buttons, titles and empty states are Spanish (spec S8)."""

    def test_home_and_header_are_in_spanish(self):
        response = self.client.get(reverse("home"), follow=True)
        self.assertContains(response, "Productos")
        self.assertContains(response, "Categoría")
        self.assertContains(response, "Nuevo producto")
        self.assertContains(response, "Cerrar sesión")

    def test_anonymous_home_is_in_spanish(self):
        response = Client().get(reverse("home"))
        self.assertContains(response, "Iniciar sesión")
        self.assertContains(
            response, "productos, fórmulas y procesos"
        )

    def test_login_page_is_in_spanish(self):
        response = Client().get(reverse("login"))
        self.assertContains(response, "Usuario")
        self.assertContains(response, "Contraseña")
        self.assertContains(response, "Entrar")

    def test_product_list_is_in_spanish(self):
        response = self.client.get(reverse("producto_list"))
        self.assertContains(response, "Productos")
        self.assertContains(response, "Nuevo producto")

    def test_form_pages_are_in_spanish(self):
        response = self.client.get(reverse("producto_create"))
        self.assertContains(response, "Nuevo producto")
        self.assertContains(response, "Guardar")
        self.assertContains(response, "Cancelar")
        response = self.client.get(
            reverse("operacion_edit", args=[self.operacion_a.pk])
        )
        self.assertContains(response, "Editar paso")

    def test_draft_page_is_in_spanish(self):
        response = self.client.get(
            reverse("version_detail", args=[self.producto_a.pk])
        )
        for text in (
            "Versión borrador",
            "Editar producto",
            "Ingredientes",
            "Añadir ingrediente",
            "Pasos del proceso",
            "Añadir paso",
            "Añadir parámetro",
            "Subir",
            "Bajar",
            "Editar paso",
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_empty_states_are_in_spanish(self):
        empresa = Empresa.objects.create(
            nombre="Empresa Gamma", categoria="bebidas"
        )
        user = Usuario.objects.create_user(
            username="gamma", password="secreto-3", empresa=empresa
        )
        client = Client()
        client.force_login(user)
        response = client.get(reverse("producto_list"))
        self.assertContains(response, "Aún no hay productos.")
        producto = Producto.objects.create(
            nombre="Vino", categoria="bebida", objetivo="ferias", empresa=empresa
        )
        Version.objects.create(
            numero=1, fecha=date.today(), producto=producto, empresa=empresa
        )
        response = client.get(reverse("version_detail", args=[producto.pk]))
        self.assertContains(response, "Aún no hay ingredientes.")
        self.assertContains(response, "Aún no hay pasos.")


class StepDescriptionTests(ScreensTestCase):
    """A step has an optional description shown under its type (spec S9)."""

    def test_step_forms_include_the_description_field(self):
        response = self.client.get(
            reverse("operacion_edit", args=[self.operacion_a.pk])
        )
        self.assertContains(response, 'name="descripcion"')
        self.assertContains(response, "Descripción")
        response = self.client.get(
            reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertContains(response, 'name="descripcion"')

    def test_add_step_saves_its_description(self):
        self.client.post(
            reverse("operacion_create", args=[self.producto_a.pk]),
            {"tipo": "Fermentación", "descripcion": "Dejar reposar 12 horas."},
        )
        operacion = Operacion.objects.for_user(self.user_a).get(
            tipo="Fermentación"
        )
        self.assertEqual(operacion.descripcion, "Dejar reposar 12 horas.")

    def test_draft_page_shows_the_description_under_the_step_type(self):
        Operacion.objects.filter(pk=self.operacion_a.pk).update(
            descripcion="Tostar a 150 grados."
        )
        response = self.client.get(
            reverse("version_detail", args=[self.producto_a.pk])
        )
        content = response.content.decode()
        self.assertIn("Tostar a 150 grados.", content)
        self.assertLess(
            content.index("Paso 1: Tostado"),
            content.index("Tostar a 150 grados."),
        )

    def test_step_without_description_renders_without_it(self):
        response = self.client.get(
            reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertNotContains(response, 'class="descripcion"')


class StepTypeOptionalTests(ScreensTestCase):
    """The step type is optional; suggestions are optional too (spec S10)."""

    def test_step_can_be_created_with_empty_type_and_description(self):
        response = self.client.post(
            reverse("operacion_create", args=[self.producto_a.pk]),
            {"tipo": "", "descripcion": "Dejar la leche reposar una noche."},
        )
        self.assertRedirects(
            response, reverse("version_detail", args=[self.producto_a.pk])
        )
        operacion = Operacion.objects.for_user(self.user_a).get(
            descripcion="Dejar la leche reposar una noche."
        )
        self.assertEqual(operacion.tipo, "")
        self.assertEqual(operacion.orden, 2)
        self.assertEqual(operacion.version, self.version_a)
        self.assertEqual(operacion.empresa, self.empresa_a)

    def test_step_form_labels_the_type_as_optional_with_a_hint(self):
        hint = "Ejemplos: Horneado o Mezclado."
        response = self.client.get(
            reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertContains(response, "Tipo (opcional)")
        self.assertContains(response, hint)
        response = self.client.get(
            reverse("operacion_edit", args=[self.operacion_a.pk])
        )
        self.assertContains(response, "Tipo (opcional)")
        self.assertContains(response, hint)

    def test_draft_page_marks_a_step_without_a_type(self):
        Operacion.objects.filter(pk=self.operacion_a.pk).update(tipo="")
        response = self.client.get(
            reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertContains(
            response, "Sin clasificar"
        )

    def test_draft_page_shows_a_step_with_a_type_as_before(self):
        response = self.client.get(
            reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertContains(response, "Paso 1: Tostado")
        self.assertNotContains(response, "Sin clasificar")

    def test_editing_a_step_keeps_an_empty_type_empty(self):
        Operacion.objects.filter(pk=self.operacion_a.pk).update(tipo="")
        response = self.client.post(
            reverse("operacion_edit", args=[self.operacion_a.pk]),
            {"tipo": "", "descripcion": "Reposar toda la noche."},
        )
        self.assertRedirects(
            response, reverse("version_detail", args=[self.producto_a.pk])
        )
        self.operacion_a.refresh_from_db()
        self.assertEqual(self.operacion_a.tipo, "")
        self.assertEqual(self.operacion_a.descripcion, "Reposar toda la noche.")

    def test_adding_a_step_without_type_confirms_without_an_empty_name(self):
        response = self.client.post(
            reverse("operacion_create", args=[self.producto_a.pk]),
            {"tipo": "", "descripcion": "Reposar toda la noche."},
            follow=True,
        )
        self.assertContains(response, "Paso añadido: Sin clasificar")


class CurrentVersionTests(ScreensTestCase):
    """The formula page shows the latest version, whatever its state."""

    def test_latest_version_is_used_even_when_it_is_frozen(self):
        latest = Version.objects.create(
            numero=2,
            estado=Version.Estado.CONGELADA,
            fecha=date.today(),
            producto=self.producto_a,
            empresa=self.empresa_a,
        )
        response = self.client.get(
            reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["version"], latest)
        self.assertContains(response, "Versión congelada para análisis")

    def test_product_without_any_version_returns_404(self):
        producto = Producto.objects.create(
            nombre="Sin fórmula",
            categoria="alimento",
            objetivo="pruebas",
            empresa=self.empresa_a,
        )
        response = self.client.get(reverse("version_detail", args=[producto.pk]))
        self.assertEqual(response.status_code, 404)

    def test_draft_page_still_shows_all_mutation_controls(self):
        response = self.client.get(
            reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Solicitar análisis")
        for url in (
            reverse("ingrediente_create", args=[self.producto_a.pk]),
            reverse("ingrediente_edit", args=[self.ingrediente_a.pk]),
            reverse("ingrediente_delete", args=[self.ingrediente_a.pk]),
            reverse("operacion_create", args=[self.producto_a.pk]),
            reverse("operacion_edit", args=[self.operacion_a.pk]),
            reverse("operacion_delete", args=[self.operacion_a.pk]),
            reverse("operacion_move", args=[self.operacion_a.pk, "up"]),
            reverse("operacion_move", args=[self.operacion_a.pk, "down"]),
            reverse("parametro_create", args=[self.operacion_a.pk]),
            reverse("parametro_edit", args=[self.parametro_a.pk]),
            reverse("parametro_delete", args=[self.parametro_a.pk]),
        ):
            with self.subTest(url=url):
                self.assertContains(response, url)


class FrozenVersionTests(ScreensTestCase):
    """A diagnosed version remains visible but cannot be mutated."""

    frozen_message = "Una versión congelada no se puede editar."

    def setUp(self):
        super().setUp()
        self.ejecucion = solicitar_diagnostico(self.version_a)
        self.version_a.refresh_from_db()

    def _formula_state(self):
        return tuple(
            list(model.objects.order_by("pk").values())
            for model in (Ingrediente, Operacion, Parametro)
        )

    def test_frozen_page_is_read_only_and_shows_analysis_status(self):
        response = self.client.get(
            reverse("version_detail", args=[self.producto_a.pk]),
            headers={"HX-Request": "true"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Versión congelada para análisis")
        self.assertContains(response, "Estado del análisis: Pendiente")
        self.assertContains(
            response, reverse("ejecucion_detail", args=[self.ejecucion.pk])
        )
        self.assertContains(response, "Cacao")
        self.assertContains(response, "Tostado")
        self.assertContains(response, "Temperatura")
        self.assertContains(response, "<form", count=1)
        self.assertContains(response, reverse(
            "version_modificar", args=[self.producto_a.pk, self.version_a.pk]
        ))
        self.assertNotContains(response, "Solicitar análisis")
        for url in (
            reverse("ingrediente_edit", args=[self.ingrediente_a.pk]),
            reverse("operacion_edit", args=[self.operacion_a.pk]),
            reverse("parametro_edit", args=[self.parametro_a.pk]),
        ):
            with self.subTest(url=url):
                self.assertNotContains(response, url)

    def test_every_frozen_mutation_url_rejects_post_and_saves_nothing(self):
        Operacion.objects.create(
            tipo="Mezclado",
            orden=2,
            version=self.version_a,
            empresa=self.empresa_a,
        )
        cases = (
            (
                "add ingredient",
                reverse("ingrediente_create", args=[self.producto_a.pk]),
                {"nombre": "Azucar", "cantidad": "30", "unidad": "g"},
            ),
            (
                "edit ingredient",
                reverse("ingrediente_edit", args=[self.ingrediente_a.pk]),
                {"nombre": "Cacao organico", "cantidad": "70", "unidad": "g"},
            ),
            (
                "delete ingredient",
                reverse("ingrediente_delete", args=[self.ingrediente_a.pk]),
                {},
            ),
            (
                "add step",
                reverse("operacion_create", args=[self.producto_a.pk]),
                {"tipo": "Envasado", "descripcion": "Envasar al vacío."},
            ),
            (
                "edit step",
                reverse("operacion_edit", args=[self.operacion_a.pk]),
                {"tipo": "Tostado suave", "descripcion": "Tostar con cuidado."},
            ),
            (
                "delete step",
                reverse("operacion_delete", args=[self.operacion_a.pk]),
                {},
            ),
            (
                "move step",
                reverse("operacion_move", args=[self.operacion_a.pk, "down"]),
                {},
            ),
            (
                "add parameter",
                reverse("parametro_create", args=[self.operacion_a.pk]),
                {"nombre": "Tiempo", "unidad": "min", "valor": "20"},
            ),
            (
                "edit parameter",
                reverse("parametro_edit", args=[self.parametro_a.pk]),
                {"nombre": "Temperatura", "unidad": "C", "valor": "160"},
            ),
            (
                "delete parameter",
                reverse("parametro_delete", args=[self.parametro_a.pk]),
                {},
            ),
        )
        before = self._formula_state()
        detail_url = reverse("version_detail", args=[self.producto_a.pk])
        for name, url, data in cases:
            with self.subTest(name=name):
                response = self.client.post(url, data, follow=True)
                self.assertEqual(response.redirect_chain, [(detail_url, 302)])
                self.assertContains(response, self.frozen_message)
                self.assertEqual(self._formula_state(), before)

    def test_frozen_edit_form_urls_redirect_without_editing(self):
        before = self._formula_state()
        detail_url = reverse("version_detail", args=[self.producto_a.pk])
        for url in (
            reverse("ingrediente_edit", args=[self.ingrediente_a.pk]),
            reverse("operacion_edit", args=[self.operacion_a.pk]),
            reverse("parametro_edit", args=[self.parametro_a.pk]),
        ):
            with self.subTest(url=url):
                response = self.client.get(url, follow=True)
                self.assertEqual(response.redirect_chain, [(detail_url, 302)])
                self.assertContains(response, self.frozen_message)
                self.assertEqual(self._formula_state(), before)
