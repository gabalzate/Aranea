"""Behavior tests for the owner decisions page and its registration form."""

from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from atributos.models import AtributoCandidato
from composicion.models import OpcionMejora
from cribado.models import SolicitudCribado
from cuentas.models import Empresa
from productos.models import Producto, Version
from validacion.models import Laboratorio, Muestra

from .models import Decision
from .services import registrar_decision

Usuario = get_user_model()


class DecisionesViewsTestCase(TestCase):
    """Two companies with one frozen product version each."""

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
        self.version_a.estado = Version.Estado.CONGELADA
        self.version_a.save(update_fields=["estado"])
        self.version_b.estado = Version.Estado.CONGELADA
        self.version_b.save(update_fields=["estado"])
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

    def _create_candidate(self, *, empresa=None, version=None, nombre=None):
        return AtributoCandidato.objects.create(
            empresa=empresa or self.empresa_a,
            version=version or self.version_a,
            nombre=nombre or "Contenido de polifenoles",
            interes_comercial="Interés del distribuidor",
            plausibilidad="Plausible por la composición",
            requisitos="Ensayo de laboratorio",
            via_evidencia=AtributoCandidato.ViaEvidencia.LABORATORIO,
        )

    def _create_option(self, *, empresa=None, version=None, descripcion=None):
        return OpcionMejora.objects.create(
            empresa=empresa or self.empresa_a,
            version=version or self.version_a,
            descripcion=descripcion or "Reducir la temperatura de horneado",
            beneficio_esperado="Conservar compuestos",
            riesgo="Cambio de textura",
            como_comprobaria="Comparar análisis de ambos lotes",
            relevancia=Decimal("1.00"),
        )

    def _create_lab(self, nombre="Laboratorio Acreditado"):
        return Laboratorio.objects.create(
            nombre=nombre,
            alcance="Alimentos y bebidas",
            metodos_acreditados="HPLC",
        )


class DecisionesPageTests(DecisionesViewsTestCase):
    def test_page_lists_decisions_with_links_to_created_records(self):
        candidate = self._create_candidate()
        option = self._create_option()
        lab = self._create_lab()
        cribado = registrar_decision(
            self.version_a,
            Decision.Tipo.CRIBADO,
            "Cribar si la plausibilidad es alta",
            atributo_candidato=candidate,
            resultado="Pendiente de resultados",
        )
        ensayo = registrar_decision(
            self.version_a,
            Decision.Tipo.ENSAYO,
            "Ensayar si el beneficio supera el costo",
            opcion_mejora=option,
            laboratorio=lab,
        )
        no_invertir = registrar_decision(
            self.version_a,
            Decision.Tipo.NO_INVERTIR,
            "No invertir si el retorno es menor que el costo",
            resultado="Se descarta la inversión",
        )

        response = self.client.get(
            reverse("decisiones_producto", args=[self.producto_a.pk])
        )

        self.assertEqual(response.status_code, 200)
        for text in (
            "Cribar si la plausibilidad es alta",
            "Pendiente de resultados",
            "Ensayar si el beneficio supera el costo",
            "No invertir si el retorno es menor que el costo",
            "Se descarta la inversión",
            cribado.solicitud_cribado.package_id,
            ensayo.muestra.lote,
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)
        self.assertContains(
            response, reverse("validacion_muestra_detail", args=[ensayo.muestra.pk])
        )
        self.assertContains(
            response,
            reverse(
                "decisiones_solicitud_cribado",
                args=[self.producto_a.pk, cribado.solicitud_cribado.pk],
            ),
        )
        self.assertContains(response, no_invertir.get_tipo_display())

    def test_page_is_locked_without_options_or_candidates(self):
        response = self.client.get(
            reverse("decisiones_producto", args=[self.producto_a.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Todavía no hay opciones que decidir")
        post = self.client.post(
            reverse("decisiones_producto", args=[self.producto_a.pk]),
            {
                "tipo": Decision.Tipo.NO_INVERTIR,
                "regla_rango": "No invertir sin opciones",
            },
        )
        self.assertEqual(post.status_code, 200)
        self.assertFalse(Decision.objects.exists())
        self.assertFalse(SolicitudCribado.objects.exists())
        self.assertFalse(Muestra.objects.exists())


class DecisionRegistroTests(DecisionesViewsTestCase):
    def test_cribado_form_registers_decision_and_creates_screening_request(self):
        candidate = self._create_candidate()
        response = self.client.post(
            reverse("decisiones_producto", args=[self.producto_a.pk]),
            {
                "tipo": Decision.Tipo.CRIBADO,
                "regla_rango": "Cribar si la plausibilidad es alta",
                "resultado": "Solicitar cribado",
                "sujeto": f"atributo:{candidate.pk}",
            },
        )
        self.assertRedirects(
            response, reverse("decisiones_producto", args=[self.producto_a.pk])
        )
        decision = Decision.objects.get()
        self.assertEqual(decision.tipo, Decision.Tipo.CRIBADO)
        self.assertEqual(decision.regla_rango, "Cribar si la plausibilidad es alta")
        self.assertEqual(decision.resultado, "Solicitar cribado")
        self.assertEqual(decision.atributo_candidato, candidate)
        self.assertIsNotNone(decision.solicitud_cribado)
        self.assertEqual(
            decision.solicitud_cribado.candidato, candidate.nombre
        )
        self.assertEqual(
            decision.solicitud_cribado.estado,
            SolicitudCribado.Estado.SOLICITADA,
        )
        self.assertFalse(Muestra.objects.exists())

    def test_no_invertir_form_records_without_creating_follow_up(self):
        self._create_option()
        response = self.client.post(
            reverse("decisiones_producto", args=[self.producto_a.pk]),
            {
                "tipo": Decision.Tipo.NO_INVERTIR,
                "regla_rango": "No invertir si el retorno es negativo",
                "resultado": "Se descarta",
            },
        )
        self.assertRedirects(
            response, reverse("decisiones_producto", args=[self.producto_a.pk])
        )
        decision = Decision.objects.get()
        self.assertEqual(decision.tipo, Decision.Tipo.NO_INVERTIR)
        self.assertEqual(decision.resultado, "Se descarta")
        self.assertFalse(SolicitudCribado.objects.exists())
        self.assertFalse(Muestra.objects.exists())

    def test_ensayo_without_registered_lab_shows_message_and_creates_nothing(self):
        option = self._create_option()
        page = self.client.get(
            reverse("decisiones_producto", args=[self.producto_a.pk])
        )
        self.assertContains(page, "DatosCol debe registrar un laboratorio")
        response = self.client.post(
            reverse("decisiones_producto", args=[self.producto_a.pk]),
            {
                "tipo": Decision.Tipo.ENSAYO,
                "regla_rango": "Ensayar si el beneficio supera el costo",
                "opcion_mejora": option.pk,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "DatosCol debe registrar un laboratorio")
        self.assertFalse(Decision.objects.exists())
        self.assertFalse(Muestra.objects.exists())

    def test_ensayo_with_lab_creates_linked_sample(self):
        option = self._create_option()
        lab = self._create_lab()
        response = self.client.post(
            reverse("decisiones_producto", args=[self.producto_a.pk]),
            {
                "tipo": Decision.Tipo.ENSAYO,
                "regla_rango": "Ensayar si el beneficio supera el costo",
                "sujeto": f"opcion:{option.pk}",
                "laboratorio": lab.pk,
            },
        )
        self.assertRedirects(
            response, reverse("decisiones_producto", args=[self.producto_a.pk])
        )
        decision = Decision.objects.get()
        self.assertEqual(decision.tipo, Decision.Tipo.ENSAYO)
        self.assertEqual(decision.opcion_mejora, option)
        self.assertIsNotNone(decision.muestra)
        self.assertEqual(decision.muestra.laboratorio, lab)
        self.assertEqual(decision.muestra.estado, Muestra.Estado.SOLICITADA)
        self.assertFalse(SolicitudCribado.objects.exists())

    def test_candidate_must_belong_to_the_product_and_company(self):
        option_a = self._create_option()
        candidate_b = self._create_candidate(
            empresa=self.empresa_b,
            version=self.version_b,
            nombre="Candidato de empresa B",
        )
        otro_producto = self._create_product(self.empresa_a, "Producto A2")
        otra_version = otro_producto.versiones.get()
        candidate_otro_producto = self._create_candidate(
            version=otra_version,
            nombre="Candidato de otro producto",
        )
        for invalid_id, label in (
            (candidate_b.pk, "empresa B"),
            (candidate_otro_producto.pk, "otro producto"),
        ):
            with self.subTest(case=label):
                response = self.client.post(
                    reverse("decisiones_producto", args=[self.producto_a.pk]),
                    {
                        "tipo": Decision.Tipo.CRIBADO,
                        "regla_rango": "Regla de cribado",
                        "atributo_candidato": invalid_id,
                        "opcion_mejora": option_a.pk,
                    },
                )
                self.assertEqual(response.status_code, 200)
                self.assertFalse(Decision.objects.exists())
                self.assertFalse(SolicitudCribado.objects.exists())

        response = self.client.post(
            reverse("decisiones_producto", args=[self.producto_a.pk]),
            {
                "tipo": Decision.Tipo.NO_INVERTIR,
                "regla_rango": "Regla de no invertir",
                "opcion_mejora": option_a.pk,
            },
        )
        self.assertRedirects(
            response, reverse("decisiones_producto", args=[self.producto_a.pk])
        )
        self.assertTrue(Decision.objects.filter(opcion_mejora=option_a).exists())


class DecisionesAccessTests(DecisionesViewsTestCase):
    def test_company_b_gets_404_on_company_a_page_and_registration(self):
        page_url = reverse("decisiones_producto", args=[self.producto_a.pk])
        self.assertEqual(self.other_client.get(page_url).status_code, 404)
        self.assertEqual(
            self.other_client.post(
                page_url,
                {
                    "tipo": Decision.Tipo.NO_INVERTIR,
                    "regla_rango": "Intento no autorizado",
                },
            ).status_code,
            404,
        )
        self.assertFalse(Decision.objects.exists())

    def test_other_company_decisions_never_appear(self):
        self._create_option(empresa=self.empresa_b, version=self.version_b)
        registrar_decision(
            self.version_b,
            Decision.Tipo.NO_INVERTIR,
            "Regla privada de empresa B",
        )
        response = self.client.get(
            reverse("decisiones_producto", args=[self.producto_a.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Regla privada de empresa B")

    def test_solicitud_cribado_detail_is_tenant_scoped(self):
        candidate = self._create_candidate()
        decision = registrar_decision(
            self.version_a,
            Decision.Tipo.CRIBADO,
            "Regla de cribado",
            atributo_candidato=candidate,
        )
        url = reverse(
            "decisiones_solicitud_cribado",
            args=[self.producto_a.pk, decision.solicitud_cribado.pk],
        )
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, decision.solicitud_cribado.package_id)
        self.assertEqual(self.other_client.get(url).status_code, 404)

    def test_anonymous_users_are_redirected_to_login(self):
        anonymous = Client()
        url = reverse("decisiones_producto", args=[self.producto_a.pk])
        response = anonymous.get(url)
        self.assertRedirects(response, f"/accounts/login/?next={url}")
        surname = anonymous.post(url, {})
        self.assertRedirects(surname, f"/accounts/login/?next={url}")
