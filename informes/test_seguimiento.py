"""Public boundaries of the platform product overview."""

from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cuentas.models import Empresa
from productos.models import Operacion, Producto, Version

from .models import EjecucionAnalisis, RevisionInforme


class SeguimientoTests(TestCase):
    url = "/informes/productos/"

    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        plataforma = Empresa.objects.create(nombre="Plataforma")
        cls.empresa = Empresa.objects.create(nombre="Empresa Alfa")
        cls.admin = users.create_superuser(username="admin", empresa=plataforma)
        cls.owner = users.create_user(username="cliente", empresa=cls.empresa)
        cls.staff = users.create_user(username="staff", empresa=plataforma, is_staff=True)

    def setUp(self):
        self.client.force_login(self.admin)

    def test_access(self):
        self.assertEqual(self.client.post(self.url).status_code, 405)
        for user in (self.owner, self.staff):
            self.client.force_login(user)
            self.assertEqual(self.client.get(self.url).status_code, 403)
            self.assertNotContains(self.client.get(reverse("home"), follow=True), self.url)
        self.client.logout()
        self.assertRedirects(self.client.get(self.url), f'{reverse("login")}?next={self.url}')

    def test_client_creation_visible_before_analysis_not_in_review_queue(self):
        self.assertContains(self.client.get(self.url), "No hay productos registrados")
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("producto_create"), {"nombre": "Café", "categoria": "Privada"}
        )
        self.assertEqual(response.status_code, 302)
        self.client.force_login(self.admin)
        response = self.client.get(self.url)
        for label in ("Empresa Alfa", "Café", "Versión 1", "Borrador", "No solicitado"):
            self.assertContains(response, label)
        for label in ("Privada", "Pendiente", "Ejecutando"):
            self.assertNotContains(response, label)
        queue = self.client.get(reverse("review_queue"))
        self.assertContains(queue, "No hay informes pendientes de revisión")
        self.assertNotContains(queue, "Café")
        self.assertContains(queue, f'href="{reverse("producto_seguimiento")}"')

    def version(self, producto, numero):
        return Version.objects.create(
            producto=producto, empresa=self.empresa, numero=numero,
            fecha=date.today(), estado=Version.Estado.CONGELADA,
        )

    def test_latest_diagnosis_and_matching_review_only(self):
        beta = Empresa.objects.create(nombre="Empresa Beta")
        Producto.objects.create(empresa=beta, nombre="Queso")
        producto = Producto.objects.create(
            empresa=self.empresa, nombre="Pan", objetivo="Objetivo privado"
        )
        current = self.version(producto, 2)
        old = self.version(producto, 1)
        Operacion.objects.create(empresa=self.empresa, version=current, orden=1, tipo="Paso privado")
        previous = EjecucionAnalisis.objects.create(empresa=self.empresa, version=old)
        historic = RevisionInforme.objects.create(empresa=self.empresa, ejecucion=previous)
        response = self.client.get(self.url)
        for label in ("Empresa Beta", "Queso", "Sin versión", "Versión 2", "Congelada", "No solicitado"):
            self.assertContains(response, label)
        self.assertNotContains(response, reverse("review_detail", args=[historic.pk]))
        for route in ("version_detail", "producto_expediente", "producto_edit"):
            self.assertNotContains(response, reverse(route, args=[producto.pk]))

        runs = EjecucionAnalisis.objects
        first = runs.create(empresa=self.empresa, version=current)
        stale = RevisionInforme.objects.create(empresa=self.empresa, ejecucion=first)
        run = runs.create(empresa=self.empresa, version=current, detalle_fallo="Error privado")
        runs.filter(pk=first.pk).update(fecha=run.fecha)
        runs.create(empresa=self.empresa, version=current, tipo=EjecucionAnalisis.Tipo.MEJORAS)
        self.assertContains(self.client.get(self.url), "Pendiente")
        for state, label in (("ejecutando", "Ejecutando"), ("fallida", "Fallida"),
                             ("ejecutando", "Ejecutando"), ("completada", "Completada")):
            run.transition_to(state)
            response = self.client.get(self.url)
            self.assertContains(response, label)
            self.assertNotContains(response, "privado")
            self.assertNotContains(response, "Publicada")
            self.assertNotContains(response, reverse("review_detail", args=[stale.pk]))
        self.assertContains(response, "Sin revisión registrada")

        review = RevisionInforme.objects.create(empresa=self.empresa, ejecucion=run)
        link = reverse("review_detail", args=[review.pk])
        for label in ("En cola", "En revisión"):
            if label == "En revisión":
                review.transition_to("en_revision")
            response = self.client.get(self.url)
            self.assertContains(response, label)
            self.assertContains(response, link)
            self.assertContains(self.client.get(reverse("review_queue")), link)
        review.transition_to("publicada")
        response = self.client.get(self.url)
        self.assertContains(response, "Publicada")
        self.assertNotContains(response, link)
        self.assertNotContains(self.client.get(reverse("review_queue")), link)
