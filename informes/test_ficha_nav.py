"""Regression tests for evidence-sheet navigation from an execution."""

from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cuentas.models import Empresa
from evidencia.models import FichaEvidencia
from informes.models import EjecucionAnalisis, RevisionInforme
from productos.models import Producto, Version

Usuario = get_user_model()


class ExecutionFichaNavigationTests(TestCase):
    def setUp(self):
        self.empresa_a = Empresa.objects.create(nombre="Empresa Alfa")
        self.empresa_b = Empresa.objects.create(nombre="Empresa Beta")
        self.user_a = Usuario.objects.create_user(
            username="alfa", password="secreto-1", empresa=self.empresa_a
        )
        self.user_b = Usuario.objects.create_user(
            username="beta", password="secreto-2", empresa=self.empresa_b
        )
        self.ejecucion_a = self.create_execution(self.empresa_a, "Producto A")
        self.ejecucion_b = self.create_execution(self.empresa_b, "Producto B")

    @staticmethod
    def create_execution(empresa, nombre):
        producto = Producto.objects.create(
            nombre=nombre,
            categoria="Lacteos",
            objetivo="venta",
            empresa=empresa,
        )
        version = Version.objects.create(
            numero=1,
            estado=Version.Estado.CONGELADA,
            fecha=date.today(),
            producto=producto,
            empresa=empresa,
        )
        return EjecucionAnalisis.objects.create(
            empresa=empresa,
            version=version,
            estado=EjecucionAnalisis.Estado.COMPLETADA,
        )

    @staticmethod
    def create_ficha(ejecucion, estado):
        revision = RevisionInforme.objects.create(
            empresa=ejecucion.empresa,
            ejecucion=ejecucion,
            estado=RevisionInforme.Estado.PUBLICADA,
        )
        return FichaEvidencia.objects.create(
            empresa=ejecucion.empresa,
            revision=revision,
            estado=estado,
        )

    def test_execution_links_only_to_its_approved_fichas(self):
        aprobada = self.create_ficha(
            self.ejecucion_a, FichaEvidencia.Estado.APROBADA_VIGENTE
        )
        pendiente = self.create_ficha(
            self.ejecucion_a, FichaEvidencia.Estado.EN_REVISION
        )
        self.client.force_login(self.user_a)

        response = self.client.get(
            reverse("ejecucion_detail", args=[self.ejecucion_a.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ver ficha de evidencia")
        self.assertContains(
            response,
            reverse("ficha_evidencia_download", args=[aprobada.pk]),
        )
        self.assertNotContains(
            response,
            reverse("ficha_evidencia_download", args=[pendiente.pk]),
        )
        self.assertNotContains(response, "Aún no hay una ficha de evidencia aprobada")

    def test_execution_notes_when_no_linked_ficha_is_approved(self):
        pendiente = self.create_ficha(
            self.ejecucion_a, FichaEvidencia.Estado.EN_REVISION
        )
        otra_ejecucion = self.create_execution(self.empresa_a, "Otro producto A")
        otra_aprobada = self.create_ficha(
            otra_ejecucion, FichaEvidencia.Estado.APROBADA_VIGENTE
        )
        self.client.force_login(self.user_a)

        response = self.client.get(
            reverse("ejecucion_detail", args=[self.ejecucion_a.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Aún no hay una ficha de evidencia aprobada")
        self.assertNotContains(response, "Ver ficha de evidencia")
        self.assertNotContains(
            response,
            reverse("ficha_evidencia_download", args=[pendiente.pk]),
        )
        self.assertNotContains(
            response,
            reverse("ficha_evidencia_download", args=[otra_aprobada.pk]),
        )

    def test_company_b_does_not_see_company_a_ficha_link(self):
        ficha_a = self.create_ficha(
            self.ejecucion_a, FichaEvidencia.Estado.APROBADA_VIGENTE
        )
        self.client.force_login(self.user_b)

        response = self.client.get(
            reverse("ejecucion_detail", args=[self.ejecucion_b.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Ver ficha de evidencia")
        self.assertNotContains(
            response,
            reverse("ficha_evidencia_download", args=[ficha_a.pk]),
        )
        ajena = self.client.get(
            reverse("ejecucion_detail", args=[self.ejecucion_a.pk])
        )
        self.assertEqual(ajena.status_code, 404)
