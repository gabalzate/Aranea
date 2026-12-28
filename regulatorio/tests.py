"""Behavior tests for the INVIMA process advisor (plan §3.12)."""

from datetime import date

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from atributos.models import AtributoCandidato, Declaracion
from cuentas.models import Empresa
from ontologia.models import NormaAplicable, Referencia
from productos.models import Producto, Version

from .services import ruta_regulatoria

Usuario = get_user_model()

ORIENTACION = (
    "orientación pendiente de validación por DatosCol; no es asesoría legal"
)


def _producto(empresa, nombre, categoria):
    producto = Producto.objects.create(
        nombre=nombre,
        categoria=categoria,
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


class RutaRegulatoriaServiceTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Empresa Alfa")
        self.bebida = _producto(self.empresa, "Jugo de mora", "bebida")

    def _norma(self, **overrides):
        values = {
            "norma": "Resolución 810 de 2021",
            "articulo": "Artículo 15",
            "condicion": "Bebidas no alcohólicas procesadas.",
            "umbral": "Azúcares <= 5 g/100 ml",
            "tarifa": "Tarifa oficial vigente",
        }
        values.update(overrides)
        return NormaAplicable.objects.create(**values)

    def _referencia(self, norma_texto, estado="verificada"):
        return Referencia.objects.create(
            identificador_oficial=norma_texto,
            cita=f"{norma_texto}. Requisitos oficiales comprobados.",
            estado_verificacion=estado,
        )

    def _candidato(self, producto, **overrides):
        version = producto.versiones.order_by("-numero").first()
        values = {
            "empresa": producto.empresa,
            "version": version,
            "nombre": "Contenido de quercetina",
            "interes_comercial": "Comunicar contenido.",
            "plausibilidad": "Plausible.",
            "requisitos": "Ensayo de laboratorio.",
            "soportes_presentes": "Composición publicada.",
            "soportes_pendientes": "Ensayo de laboratorio del lote.",
            "costo_validacion": "Por estimar.",
            "via_evidencia": AtributoCandidato.ViaEvidencia.COMPOSICION,
            "estado": AtributoCandidato.Estado.CANDIDATO,
        }
        values.update(overrides)
        return AtributoCandidato.objects.create(**values)

    def test_route_returns_category_via_and_steps(self):
        casos = (
            ("bebida alcohólica", "Registro sanitario"),
            ("lácteos", "Registro sanitario"),
            ("bebida", "Notificación sanitaria"),
            ("alimento primario", "Permiso sanitario"),
        )
        for categoria, via_esperada in casos:
            with self.subTest(categoria=categoria):
                producto = _producto(
                    self.empresa, f"Producto {categoria}", categoria
                )
                ruta = ruta_regulatoria(producto)["ruta"]
                self.assertEqual(ruta["via"], via_esperada)
                self.assertTrue(ruta["nivel_riesgo"])
                self.assertTrue(ruta["pasos"])
                for paso in ruta["pasos"]:
                    self.assertTrue(paso["nombre"])
                    self.assertTrue(paso["descripcion"])
                    self.assertTrue(paso["documentos"])

    def test_route_is_labelled_orientation_not_legal_advice(self):
        resultado = ruta_regulatoria(self.bebida)
        self.assertEqual(resultado["orientacion"], ORIENTACION)

    def test_applicable_norms_include_source_and_unverified_is_pending(self):
        norma_ok = self._norma()
        self._referencia("Resolución 810 de 2021")
        norma_sin_fuente = self._norma(
            norma="Resolución 999 de 2026",
            articulo="Artículo 3",
            umbral="No especificado",
            tarifa="",
        )
        self._referencia("Resolución 999 de 2026", estado="pendiente")

        resultado = ruta_regulatoria(self.bebida)

        aplicables = resultado["requisitos_aplicables"]
        self.assertEqual(len(aplicables), 1)
        requisito = aplicables[0]
        self.assertEqual(requisito["norma"], norma_ok.norma)
        self.assertEqual(requisito["articulo"], norma_ok.articulo)
        self.assertEqual(requisito["condicion"], norma_ok.condicion)
        self.assertEqual(requisito["umbral"], norma_ok.umbral)
        self.assertEqual(requisito["tarifa"], norma_ok.tarifa)
        self.assertIn("Resolución 810 de 2021", requisito["fuente"])
        self.assertNotIn(
            norma_sin_fuente.norma,
            [item["norma"] for item in aplicables],
        )

        pendientes = resultado["requisitos_pendientes"]
        self.assertEqual(len(pendientes), 1)
        self.assertEqual(pendientes[0]["norma"], norma_sin_fuente.norma)
        self.assertEqual(pendientes[0]["estado"], "pendiente")
        self.assertTrue(pendientes[0]["motivo"])

    def test_declaration_norm_is_relevant_even_if_category_does_not_match(self):
        candidato = self._candidato(self.bebida)
        norma = self._norma(
            norma="Resolución 1234 de 2026",
            condicion="Condición particular sin coincidencia de categoría.",
        )
        self._referencia(norma.norma)
        Declaracion.objects.create(
            empresa=self.empresa,
            candidato=candidato,
            texto="Declaración de prueba.",
            categoria="contenido",
            via_regulatoria="Resolución 1234 de 2026.",
            pendientes="Revisión regulatoria.",
            norma=norma,
        )
        self._norma(
            norma="Resolución 5555 de 2026",
            condicion="Productos cárnicos.",
        )

        resultado = ruta_regulatoria(self.bebida)

        nombres = [item["norma"] for item in resultado["requisitos_aplicables"]]
        self.assertEqual(nombres, [norma.norma])

    def test_pendientes_per_candidate_include_pending_supports_and_step(self):
        candidato = self._candidato(self.bebida)
        Declaracion.objects.create(
            empresa=self.empresa,
            candidato=candidato,
            texto="Contenido de quercetina: 100 mg.",
            categoria="contenido",
            via_regulatoria="Declaración de contenido.",
            pendientes="Revisión regulatoria de DatosCol.",
        )

        pendientes = ruta_regulatoria(self.bebida)["pendientes"]
        self.assertEqual(len(pendientes), 1)
        item = pendientes[0]
        self.assertEqual(item["nombre"], candidato.nombre)
        self.assertEqual(
            item["soportes_pendientes"], candidato.soportes_pendientes
        )
        self.assertEqual(
            item["paso_que_destraba"], "Preparación del expediente"
        )
        self.assertEqual(len(item["declaraciones"]), 1)
        declaracion = item["declaraciones"][0]
        self.assertEqual(
            declaracion["pendientes"], "Revisión regulatoria de DatosCol."
        )
        self.assertEqual(
            declaracion["paso_que_destraba"],
            "Evaluación técnica y regulatoria",
        )

    def test_pendientes_are_scoped_to_the_product_company(self):
        otra_empresa = Empresa.objects.create(nombre="Empresa Beta")
        otro_producto = _producto(otra_empresa, "Otra bebida", "bebida")
        self._candidato(otro_producto, nombre="Candidato ajeno")

        pendientes = ruta_regulatoria(self.bebida)["pendientes"]

        self.assertEqual(pendientes, [])

    def test_referral_message_names_allied_specialists_and_ready_expediente(self):
        remision = ruta_regulatoria(self.bebida)["remision"]
        mensaje = remision["mensaje"]
        self.assertIn("especialistas regulatorios aliados de DatosCol", mensaje)
        self.assertIn("firma formal ante el INVIMA", mensaje)
        self.assertIn("expediente", mensaje.lower())
        self.assertTrue(remision["expediente_listo"])


class AsesorInvimaViewTests(TestCase):
    def setUp(self):
        self.empresa_a = Empresa.objects.create(nombre="Empresa Alfa")
        self.empresa_b = Empresa.objects.create(nombre="Empresa Beta")
        self.user_a = Usuario.objects.create_user(
            username="alfa", password="secreto-1", empresa=self.empresa_a
        )
        self.user_b = Usuario.objects.create_user(
            username="beta", password="secreto-2", empresa=self.empresa_b
        )
        self.producto_a = _producto(self.empresa_a, "Jugo de mora", "bebida")
        self.producto_b = _producto(self.empresa_b, "Otra bebida", "bebida")
        self.version_a = self.producto_a.versiones.get()
        self.client.force_login(self.user_a)
        self.other_client = Client()
        self.other_client.force_login(self.user_b)
        self.url = reverse("asesor_invima", args=[self.producto_a.pk])

    def _create_regulatory_data(self):
        norma_ok = NormaAplicable.objects.create(
            norma="Resolución 810 de 2021",
            articulo="Artículo 15",
            condicion="Bebidas no alcohólicas.",
            umbral="Azúcar total",
            tarifa="Tarifa oficial",
        )
        Referencia.objects.create(
            identificador_oficial="Resolución 810 de 2021",
            cita="Resolución 810 de 2021. Requisitos oficiales.",
            estado_verificacion=Referencia.EstadoVerificacion.VERIFICADA,
        )
        norma_pendiente = NormaAplicable.objects.create(
            norma="Resolución 999 de 2026",
            articulo="Artículo 3",
            condicion="Bebidas no alcohólicas.",
            umbral="No especificado",
        )
        candidato = AtributoCandidato.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            nombre="Contenido de quercetina",
            interes_comercial="Comunicar contenido.",
            plausibilidad="Plausible.",
            requisitos="Ensayo de laboratorio.",
            soportes_pendientes="Ensayo de laboratorio del lote.",
            via_evidencia=AtributoCandidato.ViaEvidencia.COMPOSICION,
        )
        Declaracion.objects.create(
            empresa=self.empresa_a,
            candidato=candidato,
            texto="Contenido de quercetina: 100 mg.",
            categoria="contenido",
            via_regulatoria="Declaración de contenido.",
            pendientes="Revisión regulatoria de DatosCol.",
        )
        return norma_ok, norma_pendiente

    def test_anonymous_users_are_redirected_to_login(self):
        anonymous = Client()
        response = anonymous.get(self.url)
        self.assertRedirects(response, f"/accounts/login/?next={self.url}")

    def test_company_b_gets_404_and_company_a_gets_200(self):
        self.assertEqual(self.other_client.get(self.url).status_code, 404)
        url_b = reverse("asesor_invima", args=[self.producto_b.pk])
        self.assertEqual(self.other_client.get(url_b).status_code, 200)

    def test_page_renders_route_requirements_pendings_and_referral(self):
        norma_ok, norma_pendiente = self._create_regulatory_data()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, ORIENTACION)
        self.assertContains(response, "Notificación sanitaria")
        self.assertContains(response, "Preparación del expediente")
        self.assertContains(response, norma_ok.norma)
        self.assertContains(response, "Artículo 15")
        self.assertContains(response, "Azúcar total")
        self.assertContains(response, "Tarifa oficial")
        self.assertContains(response, "Resolución 810 de 2021")
        self.assertContains(response, norma_pendiente.norma)
        self.assertContains(response, "PENDIENTE")
        self.assertContains(response, "Ensayo de laboratorio del lote.")
        self.assertContains(response, "Revisión regulatoria de DatosCol.")
        self.assertContains(
            response, "especialistas regulatorios aliados de DatosCol"
        )
        context = response.context
        self.assertEqual(
            [item["norma"] for item in context["requisitos_aplicables"]],
            [norma_ok.norma],
        )
        self.assertEqual(
            [item["norma"] for item in context["requisitos_pendientes"]],
            [norma_pendiente.norma],
        )

    def test_expediente_hub_shows_unlocked_invima_advisor_card(self):
        response = self.client.get(
            reverse("producto_expediente", args=[self.producto_a.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Asesor INVIMA")
        self.assertContains(response, self.url)
