"""Behavior tests for the owner-facing product hub (expediente)."""

from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from atributos.models import AtributoCandidato
from composicion.models import OpcionMejora, ResultadoComposicion
from cuentas.models import Empresa
from decisiones.models import Decision
from evidencia.models import FichaEvidencia
from informes.models import EjecucionAnalisis, RevisionInforme
from productos.models import Ingrediente, Operacion, Producto, Version

Usuario = get_user_model()


class ExpedienteTestCase(TestCase):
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
        self.url = reverse("producto_expediente", args=[self.producto_a.pk])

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

    def _add_ingredients_and_steps(self):
        Ingrediente.objects.create(
            nombre="Cacao",
            cantidad=Decimal("70"),
            unidad="g",
            version=self.version_a,
            empresa=self.empresa_a,
        )
        Operacion.objects.create(
            tipo="Tostado",
            orden=1,
            version=self.version_a,
            empresa=self.empresa_a,
        )

    def _add_ingredient_without_quantity(self):
        Ingrediente.objects.create(
            nombre="Cacao",
            cantidad=None,
            unidad="g",
            version=self.version_a,
            empresa=self.empresa_a,
        )

    def _published_revision(self, tipo):
        ejecucion = EjecucionAnalisis.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            tipo=tipo,
            estado=EjecucionAnalisis.Estado.COMPLETADA,
        )
        return RevisionInforme.objects.create(
            empresa=self.empresa_a,
            ejecucion=ejecucion,
            estado=RevisionInforme.Estado.PUBLICADA,
        )

    def _add_candidate(self):
        return AtributoCandidato.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            nombre="Antioxidante",
            interes_comercial="Salud",
            plausibilidad="Alta",
            requisitos="Medición",
            via_evidencia=AtributoCandidato.ViaEvidencia.COMPOSICION,
        )


class ExpedienteAccessTests(ExpedienteTestCase):
    def test_anonymous_users_are_redirected_to_login(self):
        anonymous = Client()
        response = anonymous.get(self.url)
        self.assertRedirects(response, f"/accounts/login/?next={self.url}")

    def test_company_b_gets_404_on_company_a_hub(self):
        response = self.other_client.get(
            reverse("producto_expediente", args=[self.producto_a.pk])
        )
        self.assertEqual(response.status_code, 404)
        ok = self.other_client.get(
            reverse("producto_expediente", args=[self.producto_b.pk])
        )
        self.assertEqual(ok.status_code, 200)

    def test_product_pages_link_to_the_hub(self):
        for url in (
            reverse("producto_list"),
            reverse("version_detail", args=[self.producto_a.pk]),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, self.url)


class ExpedienteLockedSectionsTests(ExpedienteTestCase):
    def test_hub_lists_all_owner_sections(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        for name in (
            "Diagnóstico",
            "Composición",
            "Mejoras",
            "Atributos",
            "Decisiones",
            "Validación",
            "Ficha de evidencia",
            "Versiones",
        ):
            self.assertContains(response, name)

    def test_minimal_product_shows_every_locked_message(self):
        response = self.client.get(self.url)
        for message in (
            "Completa tus ingredientes y tu proceso",
            "Añade las cantidades de los ingredientes",
            "Esperando el diagnóstico",
            "Esperando la estimación de composición",
            "Todavía no hay opciones que decidir",
            "No se ha decidido ningún ensayo",
            "Falta decidir sobre un atributo",
            "Registra un cambio para poder comparar",
        ):
            with self.subTest(message=message):
                self.assertContains(response, message)
        self.assertNotContains(
            response, reverse("composicion_producto", args=[self.producto_a.pk])
        )
        self.assertNotContains(
            response, reverse("mejoras_producto", args=[self.producto_a.pk])
        )

    def test_ingredients_without_quantities_still_block_composition(self):
        self._add_ingredient_without_quantity()
        Operacion.objects.create(
            tipo="Tostado",
            orden=1,
            version=self.version_a,
            empresa=self.empresa_a,
        )
        response = self.client.get(self.url)
        self.assertNotContains(response, "Completa tus ingredientes y tu proceso")
        self.assertContains(response, "Añade las cantidades de los ingredientes")
        self.assertNotContains(
            response, reverse("composicion_producto", args=[self.producto_a.pk])
        )

    def test_ingredients_and_steps_with_quantities_unlock_diagnosis_and_composition(self):
        self._add_ingredients_and_steps()
        response = self.client.get(self.url)
        self.assertNotContains(response, "Completa tus ingredientes y tu proceso")
        self.assertNotContains(response, "Añade las cantidades de los ingredientes")
        self.assertContains(
            response, reverse("composicion_producto", args=[self.producto_a.pk])
        )

    def test_published_diagnosis_unlocks_improvements_and_links_execution(self):
        self._add_ingredients_and_steps()
        revision = self._published_revision(EjecucionAnalisis.Tipo.DIAGNOSTICO)
        response = self.client.get(self.url)
        self.assertNotContains(response, "Esperando el diagnóstico")
        self.assertContains(
            response, reverse("mejoras_producto", args=[self.producto_a.pk])
        )
        self.assertContains(
            response, reverse("ejecucion_detail", args=[revision.ejecucion.pk])
        )

    def test_published_composition_unlocks_attributes(self):
        revision = self._published_revision(EjecucionAnalisis.Tipo.COMPOSICION)
        ResultadoComposicion.objects.create(
            empresa=self.empresa_a,
            ejecucion=revision.ejecucion,
            version=self.version_a,
            compuesto_nombre="Limoneno",
            cantidad_estimada=Decimal("1"),
            unidad="mg",
            procedencia=ResultadoComposicion.Procedencia.CALCULADA,
            certeza="confirmada",
        )
        response = self.client.get(self.url)
        self.assertNotContains(response, "Esperando la estimación de composición")

    def test_option_or_candidate_unlocks_decisions(self):
        self._add_candidate()
        response = self.client.get(self.url)
        self.assertNotContains(response, "Todavía no hay opciones que decidir")

    def test_improvement_option_also_unlocks_decisions(self):
        OpcionMejora.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            descripcion="Ajustar la mezcla",
            beneficio_esperado="Mejora",
            riesgo="Bajo",
            como_comprobaria="Medir",
            relevancia=Decimal("0.50"),
        )
        response = self.client.get(self.url)
        self.assertNotContains(response, "Todavía no hay opciones que decidir")

    def test_assay_decision_unlocks_validation(self):
        Decision.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            tipo=Decision.Tipo.ENSAYO,
            regla_rango="Rango acordado",
        )
        response = self.client.get(self.url)
        self.assertNotContains(response, "No se ha decidido ningún ensayo")
        self.assertContains(response, reverse("validacion_muestras"))

    def test_decision_on_attribute_without_approved_sheet_shows_in_review(self):
        candidate = self._add_candidate()
        Decision.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            tipo=Decision.Tipo.ENSAYO,
            regla_rango="Rango acordado",
            atributo_candidato=candidate,
        )
        response = self.client.get(self.url)
        self.assertNotContains(response, "Falta decidir sobre un atributo")
        self.assertContains(response, "Ficha en revisión")

    def test_approved_sheet_and_attribute_decision_unlock_ficha(self):
        candidate = self._add_candidate()
        Decision.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            tipo=Decision.Tipo.ENSAYO,
            regla_rango="Rango acordado",
            atributo_candidato=candidate,
        )
        revision = self._published_revision(EjecucionAnalisis.Tipo.COMPOSICION)
        ficha = FichaEvidencia.objects.create(
            empresa=self.empresa_a,
            revision=revision,
            estado=FichaEvidencia.Estado.APROBADA_VIGENTE,
        )
        response = self.client.get(self.url)
        self.assertNotContains(response, "Ficha en revisión")
        self.assertNotContains(response, "Falta decidir sobre un atributo")
        self.assertContains(
            response, reverse("ficha_evidencia_download", args=[ficha.pk])
        )

    def test_two_versions_link_comparison(self):
        Version.objects.create(
            numero=2,
            fecha=date.today(),
            producto=self.producto_a,
            empresa=self.empresa_a,
        )
        response = self.client.get(self.url)
        self.assertContains(
            response, reverse("version_compare", args=[self.producto_a.pk])
        )
        self.assertNotContains(response, "Registra un cambio para poder comparar")
