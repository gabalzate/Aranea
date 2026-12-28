"""Behavior tests for the owner validation page and hub section links."""

import tempfile
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from atributos.models import AtributoCandidato
from cuentas.models import Empresa
from decisiones.models import Decision
from informes.models import EjecucionAnalisis, RevisionInforme
from productos.models import Producto, Version
from validacion.models import Laboratorio, Muestra, ResultadoAnalitico

Usuario = get_user_model()


class ValidationViewsFixtureTest(TestCase):
    def setUp(self):
        self.empresa_a = Empresa.objects.create(nombre="Empresa Alfa")
        self.empresa_b = Empresa.objects.create(nombre="Empresa Beta")
        self.user_a = Usuario.objects.create_user(
            username="alfa-validacion",
            password="secreto-1",
            empresa=self.empresa_a,
        )
        self.user_b = Usuario.objects.create_user(
            username="beta-validacion",
            password="secreto-2",
            empresa=self.empresa_b,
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

    def _create_laboratorio(self, nombre="Laboratorio Acreditado"):
        return Laboratorio.objects.create(
            nombre=nombre,
            alcance="Alimentos y bebidas",
            metodos_acreditados="HPLC",
        )

    def _create_muestra(self, *, empresa, version, lote, laboratorio, **extra):
        return Muestra.objects.create(
            empresa=empresa,
            version=version,
            lote=lote,
            laboratorio=laboratorio,
            **extra,
        )

    def _create_resultado(self, *, empresa, muestra, analito, valor="12.5"):
        return ResultadoAnalitico.objects.create(
            empresa=empresa,
            muestra=muestra,
            analito=analito,
            valor=Decimal(valor),
            unidad="mg/100 g",
            metodo="HPLC",
        )


class OwnerValidationPageTests(ValidationViewsFixtureTest):
    def setUp(self):
        super().setUp()
        self.media_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.media_directory.cleanup)
        media_override = override_settings(MEDIA_ROOT=self.media_directory.name)
        media_override.enable()
        self.addCleanup(media_override.disable)
        self.laboratorio_a = self._create_laboratorio("Laboratorio Alfa")
        self.laboratorio_b = self._create_laboratorio("Laboratorio Beta")
        self.muestra_a = self._create_muestra(
            empresa=self.empresa_a,
            version=self.version_a,
            lote="LOTE-A-001",
            laboratorio=self.laboratorio_a,
            estado=Muestra.Estado.INFORME_CARGADO,
        )
        self.muestra_a.informe_pdf.save(
            "informe-a.pdf", ContentFile(b"%PDF-1.4\nInforme"), save=True
        )
        self.muestra_b = self._create_muestra(
            empresa=self.empresa_b,
            version=self.version_b,
            lote="LOTE-B-PRIVADO",
            laboratorio=self.laboratorio_b,
        )
        self.resultado_a = self._create_resultado(
            empresa=self.empresa_a,
            muestra=self.muestra_a,
            analito="Cafeína",
        )
        self.resultado_b = self._create_resultado(
            empresa=self.empresa_b,
            muestra=self.muestra_b,
            analito="Resultado privado de empresa B",
            valor="99.9",
        )

    def test_owner_page_shows_own_samples_and_measured_results(self):
        response = self.client.get(reverse("validacion_muestras"))

        self.assertEqual(response.status_code, 200)
        for text in (
            "Laboratorio Alfa",
            "LOTE-A-001",
            "Informe cargado",
            "Cafeína",
            "12.5",
            "mg/100 g",
            "HPLC",
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)
        self.assertContains(
            response,
            reverse("validacion_muestra_informe", args=[self.muestra_a.pk]),
        )
        self.assertNotContains(response, "LOTE-B-PRIVADO")
        self.assertNotContains(response, "Laboratorio Beta")
        self.assertNotContains(response, "Resultado privado de empresa B")
        self.assertNotContains(
            response,
            reverse("validacion_muestra_informe", args=[self.muestra_b.pk]),
        )

    def test_owner_detail_shows_only_own_measured_results(self):
        response = self.client.get(
            reverse("validacion_muestra_detail", args=[self.muestra_a.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Cafeína")
        self.assertContains(response, "mg/100 g")
        self.assertNotContains(response, "Resultado privado de empresa B")

        other = self.other_client.get(
            reverse("validacion_muestra_detail", args=[self.muestra_a.pk])
        )
        self.assertEqual(other.status_code, 404)


class HubSectionLinkTests(ValidationViewsFixtureTest):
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

    def setUp(self):
        super().setUp()
        self.hub_url = reverse("producto_expediente", args=[self.producto_a.pk])

    def test_locked_sections_have_no_links(self):
        response = self.client.get(self.hub_url)

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(
            response, reverse("atributos_producto", args=[self.producto_a.pk])
        )
        self.assertNotContains(
            response, reverse("decisiones_producto", args=[self.producto_a.pk])
        )
        self.assertNotContains(response, reverse("validacion_muestras"))

    def test_published_composition_links_to_atributos(self):
        self._published_revision(EjecucionAnalisis.Tipo.COMPOSICION)

        response = self.client.get(self.hub_url)

        self.assertContains(
            response, reverse("atributos_producto", args=[self.producto_a.pk])
        )
        self.assertContains(response, "Ver atributos")
        self.assertNotContains(response, "Sección disponible próximamente.")

    def test_candidate_links_to_decisiones(self):
        AtributoCandidato.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            nombre="Antioxidante",
            interes_comercial="Salud",
            plausibilidad="Alta",
            requisitos="Medición",
            via_evidencia=AtributoCandidato.ViaEvidencia.COMPOSICION,
        )

        response = self.client.get(self.hub_url)

        self.assertContains(
            response, reverse("decisiones_producto", args=[self.producto_a.pk])
        )
        self.assertContains(response, "Ver decisiones")
        self.assertNotContains(response, "Sección disponible próximamente.")

    def test_assay_decision_links_to_validacion(self):
        Decision.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            tipo=Decision.Tipo.ENSAYO,
            regla_rango="Rango acordado",
        )

        response = self.client.get(self.hub_url)

        self.assertContains(response, reverse("validacion_muestras"))
        self.assertContains(response, "Ver validación")
        self.assertNotContains(response, "No se ha decidido ningún ensayo")
