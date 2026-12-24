"""Behavior tests for deterministic, tenant-scoped version comparison (T1)."""

from datetime import date, datetime, timezone
from decimal import Decimal
from urllib.parse import quote

from django.test import Client
from django.urls import reverse

from informes.models import Aseveracion, EjecucionAnalisis, RevisionInforme
from productos.models import Ingrediente, Operacion, Producto, Version
from productos.test_views import ScreensTestCase


class VersionComparisonTests(ScreensTestCase):
    def create_second_version(self):
        self.version_2 = Version.objects.create(
            numero=2,
            fecha=date.today(),
            producto=self.producto_a,
            empresa=self.empresa_a,
        )
        return self.version_2

    def comparison_url(self, product=None):
        return reverse(
            "version_compare", args=[(product or self.producto_a).pk]
        )

    def compare(self, first=None, second=None, client=None):
        first = first or self.version_a
        second = second or self.version_2
        return (client or self.client).get(
            self.comparison_url(), {"a": first.pk, "b": second.pk}
        )

    def test_comparison_shows_added_removed_and_changed_ingredients(self):
        self.create_second_version()
        removed = Ingrediente.objects.create(
            nombre="Azúcar",
            cantidad=30,
            unidad="g",
            proveedor="Proveedor antiguo",
            version=self.version_a,
            empresa=self.empresa_a,
        )
        changed_a = self.ingrediente_a
        changed_b = Ingrediente.objects.create(
            nombre="Cacao",
            cantidad=75,
            unidad="kg",
            proveedor="Proveedor nuevo",
            version=self.version_2,
            empresa=self.empresa_a,
        )
        added = Ingrediente.objects.create(
            nombre="Miel",
            cantidad=10,
            unidad="ml",
            version=self.version_2,
            empresa=self.empresa_a,
        )

        response = self.compare()

        self.assertEqual(response.status_code, 200)
        diff = response.context["diff_ingredientes"]
        self.assertEqual(diff["agregados"], [added])
        self.assertEqual(diff["eliminados"], [removed])
        self.assertEqual(len(diff["modificados"]), 1)
        changed = diff["modificados"][0]
        self.assertEqual(changed["antes"], changed_a)
        self.assertEqual(changed["despues"], changed_b)
        self.assertEqual(
            changed["cambios"],
            [
                {
                    "etiqueta": "Cantidad",
                    "antes": Decimal("70.000"),
                    "despues": Decimal("75.000"),
                },
                {"etiqueta": "Unidad", "antes": "g", "despues": "kg"},
                {
                    "etiqueta": "Proveedor",
                    "antes": "",
                    "despues": "Proveedor nuevo",
                },
            ],
        )
        self.assertContains(response, "Ingredientes añadidos")
        self.assertContains(response, "Ingredientes eliminados")
        self.assertContains(response, "Ingredientes modificados")

    def test_comparison_shows_added_removed_modified_and_reordered_steps(self):
        self.create_second_version()
        removed = Operacion.objects.create(
            tipo="Mezclado",
            orden=2,
            version=self.version_a,
            empresa=self.empresa_a,
        )
        moved_a = Operacion.objects.create(
            tipo="Envasado",
            descripcion="Envasar al vacío.",
            orden=3,
            version=self.version_a,
            empresa=self.empresa_a,
        )
        modified_b = Operacion.objects.create(
            tipo="Tostado fino",
            descripcion="Tostar lentamente.",
            orden=1,
            ejecutada_por_tercero=True,
            version=self.version_2,
            empresa=self.empresa_a,
        )
        moved_b = Operacion.objects.create(
            tipo="Envasado",
            descripcion="Envasar al vacío.",
            orden=2,
            version=self.version_2,
            empresa=self.empresa_a,
        )
        added = Operacion.objects.create(
            tipo="Embalaje",
            orden=3,
            version=self.version_2,
            empresa=self.empresa_a,
        )

        response = self.compare()

        self.assertEqual(response.status_code, 200)
        diff = response.context["diff_pasos"]
        self.assertEqual(diff["agregados"], [added])
        self.assertEqual(diff["eliminados"], [removed])
        self.assertEqual(
            diff["movidos"],
            [{"antes": moved_a, "despues": moved_b}],
        )
        self.assertEqual(len(diff["modificados"]), 1)
        modified = diff["modificados"][0]
        self.assertEqual(modified["antes"], self.operacion_a)
        self.assertEqual(modified["despues"], modified_b)
        self.assertEqual(
            [change["etiqueta"] for change in modified["cambios"]],
            ["Tipo", "Descripción", "Maquila"],
        )
        self.assertContains(response, "Pasos añadidos")
        self.assertContains(response, "Pasos eliminados")
        self.assertContains(response, "Pasos modificados")
        self.assertContains(response, "Cambios de orden")

    def test_comparison_lists_published_revisions_and_assertion_counts(self):
        self.create_second_version()
        execution_a = EjecucionAnalisis.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            estado=EjecucionAnalisis.Estado.COMPLETADA,
        )
        execution_b = EjecucionAnalisis.objects.create(
            empresa=self.empresa_a,
            version=self.version_2,
            estado=EjecucionAnalisis.Estado.COMPLETADA,
        )
        decision = datetime(2026, 12, 23, 10, 30, tzinfo=timezone.utc)
        published_a = RevisionInforme.objects.create(
            empresa=self.empresa_a,
            ejecucion=execution_a,
            estado=RevisionInforme.Estado.PUBLICADA,
            revisor=self.user_a,
            fecha_decision=decision,
        )
        published_b = RevisionInforme.objects.create(
            empresa=self.empresa_a,
            ejecucion=execution_b,
            estado=RevisionInforme.Estado.PUBLICADA,
            revisor=self.user_a,
            fecha_decision=decision,
        )
        unpublished = RevisionInforme.objects.create(
            empresa=self.empresa_a,
            ejecucion=execution_a,
            estado=RevisionInforme.Estado.EN_REVISION,
        )
        for text in ("Primera aseveración", "Segunda aseveración"):
            Aseveracion.objects.create(
                empresa=self.empresa_a,
                ejecucion=execution_a,
                texto=text,
                procedencia=Aseveracion.Procedencia.DECLARADA,
                certeza=Aseveracion.Certeza.CONFIRMADA,
            )

        response = self.compare()

        self.assertEqual(response.status_code, 200)
        history = dict(response.context["historial_por_version"])
        self.assertEqual(history[self.version_a], [published_a])
        self.assertEqual(history[self.version_2], [published_b])
        self.assertEqual(history[self.version_a][0].total_aseveraciones, 2)
        self.assertEqual(history[self.version_2][0].total_aseveraciones, 0)
        self.assertContains(response, "Historial de revisiones publicadas")
        self.assertContains(response, f"Revisión #{published_a.pk}")
        self.assertContains(response, "2 aseveraciones")
        self.assertContains(response, "0 aseveraciones")
        self.assertContains(response, "alfa")
        self.assertContains(response, decision.strftime("%d/%m/%Y"))
        self.assertNotContains(response, f"Revisión #{unpublished.pk}")

    def test_comparison_requires_two_versions(self):
        response = self.client.get(self.comparison_url())

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response, "La comparación requiere al menos dos versiones."
        )

    def test_comparison_form_offers_the_products_versions(self):
        self.create_second_version()

        response = self.client.get(self.comparison_url())

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="a"')
        self.assertContains(response, 'name="b"')
        self.assertContains(response, "Versión 1")
        self.assertContains(response, "Versión 2")

    def test_comparison_link_appears_only_with_two_versions(self):
        detail_url = reverse("version_detail", args=[self.producto_a.pk])
        comparison_url = self.comparison_url()
        response = self.client.get(detail_url)
        self.assertNotContains(response, comparison_url)

        self.create_second_version()
        response = self.client.get(detail_url)
        self.assertContains(response, comparison_url)
        self.assertContains(response, "Comparar versiones")

    def test_company_b_and_cross_company_versions_get_404(self):
        self.create_second_version()
        company_b_version = self.producto_b.versiones.get()

        response = self.compare(client=self.other_client)
        self.assertEqual(response.status_code, 404)
        response = self.compare(second=company_b_version)
        self.assertEqual(response.status_code, 404)

    def test_version_from_another_product_gets_404(self):
        self.create_second_version()
        other_product = Producto.objects.create(
            nombre="Otro producto",
            categoria="alimento",
            objetivo="pruebas",
            empresa=self.empresa_a,
        )
        other_version = Version.objects.create(
            numero=1,
            fecha=date.today(),
            producto=other_product,
            empresa=self.empresa_a,
        )

        response = self.compare(second=other_version)

        self.assertEqual(response.status_code, 404)

    def test_anonymous_user_is_redirected_to_login(self):
        self.create_second_version()
        url = self.comparison_url()
        target = f"{url}?a={self.version_a.pk}&b={self.version_2.pk}"

        response = Client().get(target)

        self.assertRedirects(
            response, f"/accounts/login/?next={quote(target, safe='/')}"
        )
