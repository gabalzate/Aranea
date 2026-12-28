"""Behavior tests for the owner attributes and declarations page."""

from datetime import date
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from cuentas.models import Empresa
from informes.models import EjecucionAnalisis, RevisionInforme
from ontologia.models import NormaAplicable
from productos.models import Producto, Version

from .models import AtributoCandidato, Declaracion, Hipotesis

Usuario = get_user_model()


class AtributosViewsTestCase(TestCase):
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

    def _published_revision(self, version, empresa, tipo):
        ejecucion = EjecucionAnalisis.objects.create(
            empresa=empresa,
            version=version,
            tipo=tipo,
            estado=EjecucionAnalisis.Estado.COMPLETADA,
        )
        return RevisionInforme.objects.create(
            empresa=empresa,
            ejecucion=ejecucion,
            estado=RevisionInforme.Estado.PUBLICADA,
        )

    def _publish_composition(self):
        return self._published_revision(
            self.version_a,
            self.empresa_a,
            EjecucionAnalisis.Tipo.COMPOSICION,
        )

    def _create_candidate(self, revision, *, version=None, empresa=None, **overrides):
        values = {
            "empresa": empresa or self.empresa_a,
            "version": version or self.version_a,
            "ejecucion": revision.ejecucion,
            "nombre": "Contenido de Quercetina",
            "interes_comercial": "Comunicar contenido de quercetina.",
            "plausibilidad": "Plausible por la composición publicada.",
            "requisitos": "Ensayo de laboratorio y revisión regulatoria.",
            "soportes_presentes": "Composición publicada: 100 mg.",
            "soportes_pendientes": "Ensayo de laboratorio del lote.",
            "costo_validacion": "Cotización de un ensayo bromatológico.",
            "via_evidencia": AtributoCandidato.ViaEvidencia.COMPOSICION,
            "estado": AtributoCandidato.Estado.CANDIDATO,
        }
        values.update(overrides)
        return AtributoCandidato.objects.create(**values)


class AtributosPageTests(AtributosViewsTestCase):
    def test_page_shows_published_candidates_declarations_and_hypotheses(self):
        self._publish_composition()
        revision = self._published_revision(
            self.version_a,
            self.empresa_a,
            EjecucionAnalisis.Tipo.ATRIBUTOS,
        )
        candidate = self._create_candidate(revision)
        norma = NormaAplicable.objects.create(
            norma="Resolución INVIMA 810",
            articulo="Artículo 10",
            condicion="Declaración de contenido de Quercetina",
            umbral=">= 50 mg",
        )
        Declaracion.objects.create(
            empresa=self.empresa_a,
            candidato=candidate,
            texto="Contenido de Quercetina: 100 mg.",
            categoria="contenido",
            via_regulatoria="Resolución INVIMA 810, Artículo 10.",
            soportes="Composición publicada: 100 mg.",
            pendientes="Revisión regulatoria y ensayo del lote.",
            norma=norma,
        )
        Hipotesis.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            enunciado="¿Qué mecanismo molecular explica el atributo?",
            estado=Hipotesis.Estado.ABIERTA,
            evidencia_cierre="Cribado molecular con controles verificados.",
        )

        response = self.client.get(
            reverse("atributos_producto", args=[self.producto_a.pk])
        )

        self.assertEqual(response.status_code, 200)
        for text in (
            "Contenido de Quercetina",
            "Composición",
            "Plausible por la composición publicada.",
            "Composición publicada: 100 mg.",
            "Ensayo de laboratorio del lote.",
            "Cotización de un ensayo bromatológico.",
            "Contenido de Quercetina: 100 mg.",
            "Resolución INVIMA 810",
            "Artículo 10",
            "Revisión regulatoria y ensayo del lote.",
            "¿Qué mecanismo molecular explica el atributo?",
            "Cribado molecular con controles verificados.",
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_unpublished_attributes_are_not_shown(self):
        ejecucion = EjecucionAnalisis.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            tipo=EjecucionAnalisis.Tipo.ATRIBUTOS,
            estado=EjecucionAnalisis.Estado.COMPLETADA,
        )
        revision = RevisionInforme.objects.create(
            empresa=self.empresa_a,
            ejecucion=ejecucion,
            estado=RevisionInforme.Estado.EN_COLA,
        )
        self._create_candidate(revision, nombre="Candidato sin publicar")
        Hipotesis.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            enunciado="¿Hipótesis sin publicar?",
        )

        response = self.client.get(
            reverse("atributos_producto", args=[self.producto_a.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Candidato sin publicar")
        self.assertNotContains(response, "¿Hipótesis sin publicar?")


class AtributosSolicitudTests(AtributosViewsTestCase):
    def test_request_requires_published_composition(self):
        url = reverse("atributos_producto", args=[self.producto_a.pk])
        response = self.client.get(url)
        self.assertContains(response, "Esperando la estimación de composición")
        self.assertContains(response, "Solicitar atributos")
        with mock.patch("atributos.views.generar_atributos_task") as task:
            post = self.client.post(
                reverse("atributos_solicitar", args=[self.producto_a.pk])
            )
        self.assertRedirects(
            post, reverse("atributos_producto", args=[self.producto_a.pk])
        )
        task.defer.assert_not_called()
        self.assertFalse(
            EjecucionAnalisis.objects.filter(
                tipo=EjecucionAnalisis.Tipo.ATRIBUTOS
            ).exists()
        )
        self.assertFalse(AtributoCandidato.objects.exists())

    def test_request_enqueues_attributes_task_without_running_inline(self):
        self._publish_composition()
        url = reverse("atributos_solicitar", args=[self.producto_a.pk])
        with mock.patch("atributos.views.generar_atributos_task") as task, mock.patch(
            "atributos.pipeline.generar_atributos"
        ) as pipeline:
            response = self.client.post(url)
        self.assertRedirects(
            response, reverse("atributos_producto", args=[self.producto_a.pk])
        )
        task.defer.assert_called_once_with(version_id=self.version_a.pk)
        pipeline.assert_not_called()
        self.assertFalse(
            EjecucionAnalisis.objects.filter(
                tipo=EjecucionAnalisis.Tipo.ATRIBUTOS
            ).exists()
        )
        self.assertFalse(AtributoCandidato.objects.exists())
        self.assertFalse(
            RevisionInforme.objects.filter(
                ejecucion__tipo=EjecucionAnalisis.Tipo.ATRIBUTOS
            ).exists()
        )


class AtributosAccessTests(AtributosViewsTestCase):
    def test_company_b_gets_404_on_company_a_pages_and_triggers(self):
        page_url = reverse("atributos_producto", args=[self.producto_a.pk])
        trigger_url = reverse("atributos_solicitar", args=[self.producto_a.pk])
        self.assertEqual(self.other_client.get(page_url).status_code, 404)
        self.assertEqual(self.other_client.post(trigger_url, {}).status_code, 404)

    def test_anonymous_users_are_redirected_to_login(self):
        anonymous = Client()
        for url in (
            reverse("atributos_producto", args=[self.producto_a.pk]),
            reverse("atributos_solicitar", args=[self.producto_a.pk]),
        ):
            with self.subTest(url=url):
                response = anonymous.get(url)
                self.assertRedirects(response, f"/accounts/login/?next={url}")
