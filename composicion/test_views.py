"""Behavior tests for the owner composition and improvements pages."""

from datetime import date
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from cuentas.models import Empresa
from informes.models import EjecucionAnalisis, RevisionInforme
from productos.models import Ingrediente, Operacion, Producto, Version

from .models import OpcionMejora, ResultadoComposicion

Usuario = get_user_model()


class ComposicionViewsTestCase(TestCase):
    """Two companies with one product version each."""

    def setUp(self):
        self.empresa_a = Empresa.objects.create(nombre="Empresa Alfa")
        self.empresa_b = Empresa.objects.create(nombre="Empresa Beta")
        self.user_a = Usuario.objects.create_user(
            username="alfa", password="secreto-1", empresa=self.empresa_a
        )
        self.user_b = Usuario.objects.create_user(
            username="beta", password="secreto-2", empresa=self.empresa_b
        )
        self.producto_a = self._create_product(self.empresa_a, "Producto A")
        self.producto_b = self._create_product(self.empresa_b, "Producto B")
        self.version_a = self.producto_a.versiones.get()
        self.version_b = self.producto_b.versiones.get()
        self.client.force_login(self.user_a)
        self.other_client = Client()
        self.other_client.force_login(self.user_b)

    @staticmethod
    def _create_product(empresa, nombre):
        producto = Producto.objects.create(
            nombre=nombre,
            categoria="alimento",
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

    def _add_quantity(self, version, empresa):
        return Ingrediente.objects.create(
            nombre="Limón",
            cantidad=Decimal("10"),
            unidad="g",
            version=version,
            empresa=empresa,
        )

    def _published_revision(self, version, empresa, tipo, **ejecucion_overrides):
        ejecucion = EjecucionAnalisis.objects.create(
            empresa=empresa,
            version=version,
            tipo=tipo,
            estado=EjecucionAnalisis.Estado.COMPLETADA,
            **ejecucion_overrides,
        )
        return RevisionInforme.objects.create(
            empresa=empresa,
            ejecucion=ejecucion,
            estado=RevisionInforme.Estado.PUBLICADA,
        )

    def _publish_diagnosis(self, version=None, empresa=None):
        return self._published_revision(
            version or self.version_a,
            empresa or self.empresa_a,
            EjecucionAnalisis.Tipo.DIAGNOSTICO,
        )


class ComposicionPageTests(ComposicionViewsTestCase):
    def test_page_shows_published_results_with_provenance_and_certainty(self):
        revision = self._published_revision(
            self.version_a,
            self.empresa_a,
            EjecucionAnalisis.Tipo.COMPOSICION,
        )
        ResultadoComposicion.objects.create(
            empresa=self.empresa_a,
            ejecucion=revision.ejecucion,
            version=self.version_a,
            compuesto_nombre="Limoneno",
            cantidad_estimada=Decimal("1.500000"),
            unidad="mg",
            procedencia=ResultadoComposicion.Procedencia.ESTIMADA,
            certeza="probable",
            supuestos="Supuesto de retención.",
        )
        response = self.client.get(
            reverse("composicion_producto", args=[self.producto_a.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Limoneno")
        self.assertContains(response, "1.500000")
        self.assertContains(response, "mg")
        self.assertContains(response, "Estimada")
        self.assertContains(response, "Probable")
        self.assertContains(response, "Supuesto de retención.")

    def test_unpublished_results_are_not_shown(self):
        ejecucion = EjecucionAnalisis.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            tipo=EjecucionAnalisis.Tipo.COMPOSICION,
            estado=EjecucionAnalisis.Estado.COMPLETADA,
        )
        RevisionInforme.objects.create(
            empresa=self.empresa_a,
            ejecucion=ejecucion,
            estado=RevisionInforme.Estado.EN_COLA,
        )
        ResultadoComposicion.objects.create(
            empresa=self.empresa_a,
            ejecucion=ejecucion,
            version=self.version_a,
            compuesto_nombre="Limoneno",
            cantidad_estimada=Decimal("1.500000"),
            unidad="mg",
            procedencia=ResultadoComposicion.Procedencia.CALCULADA,
            certeza="confirmada",
        )
        response = self.client.get(
            reverse("composicion_producto", args=[self.producto_a.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Limoneno")

    def test_request_requires_ingredient_quantities_and_rejects_without_them(self):
        url = reverse("composicion_producto", args=[self.producto_a.pk])
        response = self.client.get(url)
        self.assertContains(response, "Añade las cantidades de los ingredientes")
        self.assertContains(response, "Solicitar composición")
        with mock.patch(
            "composicion.views.calcular_composicion_task"
        ) as task:
            post = self.client.post(
                reverse("composicion_solicitar", args=[self.producto_a.pk])
            )
        self.assertRedirects(
            post, reverse("composicion_producto", args=[self.producto_a.pk])
        )
        task.defer.assert_not_called()
        self.assertFalse(
            EjecucionAnalisis.objects.filter(
                tipo=EjecucionAnalisis.Tipo.COMPOSICION
            ).exists()
        )

    def test_request_enqueues_composition_task_without_running_inline(self):
        self._add_quantity(self.version_a, self.empresa_a)
        url = reverse("composicion_solicitar", args=[self.producto_a.pk])
        with mock.patch(
            "composicion.views.calcular_composicion_task"
        ) as task, mock.patch(
            "composicion.pipeline.calcular_composicion"
        ) as pipeline:
            response = self.client.post(url)
        self.assertRedirects(
            response, reverse("composicion_producto", args=[self.producto_a.pk])
        )
        task.defer.assert_called_once_with(version_id=self.version_a.pk)
        pipeline.assert_not_called()
        self.assertFalse(
            EjecucionAnalisis.objects.filter(
                tipo=EjecucionAnalisis.Tipo.COMPOSICION
            ).exists()
        )
        self.assertFalse(RevisionInforme.objects.exists())

    def test_page_shows_latest_execution_status(self):
        self._add_quantity(self.version_a, self.empresa_a)
        self._published_revision(
            self.version_a,
            self.empresa_a,
            EjecucionAnalisis.Tipo.COMPOSICION,
        )
        response = self.client.get(
            reverse("composicion_producto", args=[self.producto_a.pk])
        )
        self.assertContains(response, "Completada")
        self.assertContains(response, "Estado: ")


class MejorasPageTests(ComposicionViewsTestCase):
    def test_page_lists_options_ranked_by_relevance_with_all_fields(self):
        self._publish_diagnosis()
        revision = self._published_revision(
            self.version_a,
            self.empresa_a,
            EjecucionAnalisis.Tipo.MEJORAS,
        )
        OpcionMejora.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            ejecucion=revision.ejecucion,
            descripcion="Opción baja",
            beneficio_esperado="Beneficio bajo",
            riesgo="Riesgo bajo",
            como_comprobaria="Medir una vez",
            relevancia=Decimal("0.20"),
        )
        OpcionMejora.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            ejecucion=revision.ejecucion,
            descripcion="Opción alta",
            beneficio_esperado="Beneficio alto",
            riesgo="Riesgo alto",
            como_comprobaria="Medir dos veces",
            relevancia=Decimal("1.50"),
        )
        response = self.client.get(
            reverse("mejoras_producto", args=[self.producto_a.pk])
        )
        content = response.content.decode()
        self.assertEqual(response.status_code, 200)
        self.assertLess(content.index("Opción alta"), content.index("Opción baja"))
        for text in (
            "Beneficio alto",
            "Riesgo alto",
            "Medir dos veces",
            "1.50",
        ):
            self.assertContains(response, text)

    def test_previously_unpublished_options_are_not_shown(self):
        self._publish_diagnosis()
        ejecucion = EjecucionAnalisis.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            tipo=EjecucionAnalisis.Tipo.MEJORAS,
            estado=EjecucionAnalisis.Estado.COMPLETADA,
        )
        RevisionInforme.objects.create(
            empresa=self.empresa_a,
            ejecucion=ejecucion,
            estado=RevisionInforme.Estado.EN_COLA,
        )
        OpcionMejora.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            ejecucion=ejecucion,
            descripcion="Opción sin publicar",
            beneficio_esperado="Beneficio",
            riesgo="Riesgo",
            como_comprobaria="Medir",
            relevancia=Decimal("0.50"),
        )
        response = self.client.get(
            reverse("mejoras_producto", args=[self.producto_a.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Opción sin publicar")

    def test_request_is_locked_until_diagnosis_is_published(self):
        url = reverse("mejoras_producto", args=[self.producto_a.pk])
        response = self.client.get(url)
        self.assertContains(response, "Esperando el diagnóstico")
        self.assertContains(response, "Solicitar mejoras")
        with mock.patch(
            "composicion.views.generar_mejoras_task"
        ) as task:
            post = self.client.post(
                reverse("mejoras_solicitar", args=[self.producto_a.pk])
            )
        self.assertRedirects(
            post, reverse("mejoras_producto", args=[self.producto_a.pk])
        )
        task.defer.assert_not_called()
        self.assertFalse(
            EjecucionAnalisis.objects.filter(
                tipo=EjecucionAnalisis.Tipo.MEJORAS
            ).exists()
        )

    def test_request_enqueues_improvements_task_without_running_inline(self):
        from telemetria.seleccion import seleccionar_modelo

        seleccionar_modelo("modelo-a")
        self._publish_diagnosis()
        url = reverse("mejoras_solicitar", args=[self.producto_a.pk])
        with mock.patch(
            "composicion.views.generar_mejoras_task"
        ) as task, mock.patch(
            "composicion.pipeline.generar_mejoras"
        ) as pipeline:
            response = self.client.post(url)
        self.assertRedirects(
            response, reverse("mejoras_producto", args=[self.producto_a.pk])
        )
        task.defer.assert_called_once_with(version_id=self.version_a.pk, modelo="modelo-a")
        pipeline.assert_not_called()
        self.assertFalse(
            EjecucionAnalisis.objects.filter(
                tipo=EjecucionAnalisis.Tipo.MEJORAS
            ).exists()
        )
        self.assertFalse(OpcionMejora.objects.exists())


class ComposicionAccessTests(ComposicionViewsTestCase):
    def test_company_b_gets_404_on_company_a_pages_and_triggers(self):
        page_urls = {
            "composicion": reverse("composicion_producto", args=[self.producto_a.pk]),
            "mejoras": reverse("mejoras_producto", args=[self.producto_a.pk]),
        }
        trigger_urls = {
            "solicitar composicion": reverse(
                "composicion_solicitar", args=[self.producto_a.pk]
            ),
            "solicitar mejoras": reverse(
                "mejoras_solicitar", args=[self.producto_a.pk]
            ),
        }
        for name, url in page_urls.items():
            with self.subTest(name=name):
                self.assertEqual(self.other_client.get(url).status_code, 404)
        for name, url in trigger_urls.items():
            with self.subTest(name=name):
                self.assertEqual(self.other_client.post(url, {}).status_code, 404)

    def test_anonymous_users_are_redirected_to_login(self):
        anonymous = Client()
        urls = [
            reverse("composicion_producto", args=[self.producto_a.pk]),
            reverse("composicion_solicitar", args=[self.producto_a.pk]),
            reverse("mejoras_producto", args=[self.producto_a.pk]),
            reverse("mejoras_solicitar", args=[self.producto_a.pk]),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = anonymous.get(url)
                self.assertRedirects(response, f"/accounts/login/?next={url}")

    def test_other_company_results_never_appear(self):
        revision = self._published_revision(
            self.version_b,
            self.empresa_b,
            EjecucionAnalisis.Tipo.COMPOSICION,
        )
        ResultadoComposicion.objects.create(
            empresa=self.empresa_b,
            ejecucion=revision.ejecucion,
            version=self.version_b,
            compuesto_nombre="Secreto Beta",
            cantidad_estimada=Decimal("2"),
            unidad="mg",
            procedencia=ResultadoComposicion.Procedencia.CALCULADA,
            certeza="confirmada",
        )
        response = self.client.get(
            reverse("composicion_producto", args=[self.producto_a.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Secreto Beta")
