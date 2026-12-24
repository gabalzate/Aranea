"""Behavior tests for investment decisions and tenant isolation."""

from datetime import date
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from atributos.models import AtributoCandidato
from composicion.models import OpcionMejora
from cribado.models import SolicitudCribado
from cuentas.managers import TenantManager
from informes.tests import InformesFixtureTestCase
from productos.models import Version
from validacion.models import Laboratorio, Muestra

from .models import Decision
from .services import registrar_decision


class DecisionFixtureTestCase(InformesFixtureTestCase):
    def setUp(self):
        super().setUp()
        self.version_a.estado = Version.Estado.CONGELADA
        self.version_a.save(update_fields=["estado"])
        self.version_b.estado = Version.Estado.CONGELADA
        self.version_b.save(update_fields=["estado"])
        self.laboratorio = Laboratorio.objects.create(
            nombre="Laboratorio Acreditado",
            alcance="Alimentos y bebidas",
            metodos_acreditados="HPLC",
        )

    def crear_opcion(self, *, empresa=None, version=None, descripcion=None):
        return OpcionMejora.objects.create(
            empresa=empresa or self.empresa_a,
            version=version or self.version_a,
            descripcion=descripcion or "Reducir la temperatura de horneado",
            beneficio_esperado="Conservar compuestos",
            riesgo="Cambio de textura",
            como_comprobaria="Comparar análisis de ambos lotes",
            relevancia=Decimal("1.00"),
        )

    def crear_atributo(self, *, empresa=None, version=None, nombre=None):
        return AtributoCandidato.objects.create(
            empresa=empresa or self.empresa_a,
            version=version or self.version_a,
            nombre=nombre or "Contenido de polifenoles",
            interes_comercial="Interés del distribuidor",
            plausibilidad="Plausible por la composición",
            requisitos="Ensayo de laboratorio",
            via_evidencia=AtributoCandidato.ViaEvidencia.LABORATORIO,
        )


class RegistrarDecisionTests(DecisionFixtureTestCase):
    def test_decision_requires_an_existing_option_or_candidate(self):
        with self.assertRaisesRegex(
            ValueError, "opción de mejora o un atributo candidato"
        ):
            registrar_decision(
                self.version_a,
                Decision.Tipo.NO_INVERTIR,
                "No invertir si el costo supera el beneficio",
            )

        self.assertFalse(Decision.objects.exists())
        self.assertFalse(SolicitudCribado.objects.exists())
        self.assertFalse(Muestra.objects.exists())

    def test_cribado_decision_creates_a_linked_screening_request(self):
        candidato = self.crear_atributo()

        decision = registrar_decision(
            self.version_a,
            Decision.Tipo.CRIBADO,
            "Cribar si la plausibilidad es alta",
            atributo_candidato=candidato,
            resultado="Pendiente de resultados",
        )

        solicitud = decision.solicitud_cribado
        self.assertIsNotNone(solicitud)
        self.assertEqual(decision.empresa, self.empresa_a)
        self.assertEqual(decision.version, self.version_a)
        self.assertEqual(decision.atributo_candidato, candidato)
        self.assertEqual(decision.regla_rango, "Cribar si la plausibilidad es alta")
        self.assertEqual(decision.resultado, "Pendiente de resultados")
        self.assertIsNotNone(decision.fecha)
        self.assertEqual(solicitud.empresa, self.empresa_a)
        self.assertEqual(solicitud.version, self.version_a)
        self.assertEqual(solicitud.candidato, candidato.nombre)
        self.assertEqual(solicitud.estado, SolicitudCribado.Estado.SOLICITADA)
        self.assertTrue(solicitud.package_id)
        self.assertIsNone(decision.muestra)
        self.assertEqual(SolicitudCribado.objects.count(), 1)
        self.assertFalse(Muestra.objects.exists())

    def test_ensayo_decision_creates_a_linked_sample(self):
        opcion = self.crear_opcion()

        decision = registrar_decision(
            self.version_a,
            Decision.Tipo.ENSAYO,
            "Ensayar si el beneficio esperado supera el costo",
            opcion_mejora=opcion,
            laboratorio=self.laboratorio,
        )

        muestra = decision.muestra
        self.assertIsNotNone(muestra)
        self.assertEqual(decision.opcion_mejora, opcion)
        self.assertEqual(muestra.empresa, self.empresa_a)
        self.assertEqual(muestra.version, self.version_a)
        self.assertEqual(muestra.laboratorio, self.laboratorio)
        self.assertEqual(muestra.estado, Muestra.Estado.SOLICITADA)
        self.assertTrue(muestra.lote)
        self.assertIsNone(decision.solicitud_cribado)
        self.assertEqual(Muestra.objects.count(), 1)
        self.assertFalse(SolicitudCribado.objects.exists())

    def test_no_invertir_records_without_creating_follow_up_requests(self):
        self.crear_opcion()

        decision = registrar_decision(
            self.version_a,
            Decision.Tipo.NO_INVERTIR,
            "No invertir si el retorno es menor que el costo",
            resultado="Se descarta la inversión",
        )

        self.assertEqual(Decision.objects.get(), decision)
        self.assertEqual(decision.tipo, Decision.Tipo.NO_INVERTIR)
        self.assertEqual(decision.resultado, "Se descarta la inversión")
        self.assertIsNone(decision.solicitud_cribado)
        self.assertIsNone(decision.muestra)
        self.assertFalse(SolicitudCribado.objects.exists())
        self.assertFalse(Muestra.objects.exists())

    def test_references_must_belong_to_the_same_version_and_company(self):
        self.crear_opcion()
        opcion_b = self.crear_opcion(empresa=self.empresa_b, version=self.version_b)
        atributo_b = self.crear_atributo(
            empresa=self.empresa_b, version=self.version_b
        )
        otra_version_a = Version.objects.create(
            numero=2,
            estado=Version.Estado.CONGELADA,
            fecha=date.today(),
            producto=self.producto_a,
            empresa=self.empresa_a,
        )
        atributo_otra_version = self.crear_atributo(version=otra_version_a)

        for values in (
            {"opcion_mejora": opcion_b},
            {"atributo_candidato": atributo_b},
            {"atributo_candidato": atributo_otra_version},
        ):
            with self.subTest(reference=next(iter(values))):
                with self.assertRaisesRegex(ValueError, "versión y empresa"):
                    registrar_decision(
                        self.version_a,
                        Decision.Tipo.NO_INVERTIR,
                        "Regla de inversión",
                        **values,
                    )
                self.assertFalse(Decision.objects.exists())
                self.assertFalse(SolicitudCribado.objects.exists())
                self.assertFalse(Muestra.objects.exists())


class DecisionTenantTests(DecisionFixtureTestCase):
    def test_company_b_cannot_read_create_or_change_company_a_decisions(self):
        self.crear_opcion()
        decision = registrar_decision(
            self.version_a,
            Decision.Tipo.NO_INVERTIR,
            "Regla privada de empresa A",
        )

        self.assertIsInstance(Decision.objects, TenantManager)
        self.assertFalse(Decision._meta.get_field("empresa").null)
        with self.assertRaises(Decision.DoesNotExist):
            Decision.objects.for_user(self.user_b).get(pk=decision.pk)
        with self.assertRaisesRegex(ValueError, "empresa"):
            Decision.objects.for_user(self.user_b).create(
                empresa=self.empresa_a,
                version=self.version_a,
                tipo=Decision.Tipo.NO_INVERTIR,
                regla_rango="Intento de empresa B",
            )
        updated = Decision.objects.for_user(self.user_b).filter(
            pk=decision.pk
        ).update(regla_rango="Cambio no autorizado")
        self.assertEqual(updated, 0)
        self.assertEqual(Decision.objects.count(), 1)
        decision.refresh_from_db()
        self.assertEqual(decision.regla_rango, "Regla privada de empresa A")

    def test_decision_rejects_parent_links_from_another_company(self):
        opcion_a = self.crear_opcion()
        atributo_a = self.crear_atributo()
        solicitud_a = SolicitudCribado.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            candidato=atributo_a.nombre,
        )
        muestra_a = Muestra.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            lote="LOTE-A",
            laboratorio=self.laboratorio,
        )
        opcion_b = self.crear_opcion(empresa=self.empresa_b, version=self.version_b)
        atributo_b = self.crear_atributo(
            empresa=self.empresa_b, version=self.version_b
        )
        solicitud_b = SolicitudCribado.objects.create(
            empresa=self.empresa_b,
            version=self.version_b,
            candidato=atributo_b.nombre,
        )
        muestra_b = Muestra.objects.create(
            empresa=self.empresa_b,
            version=self.version_b,
            lote="LOTE-B",
            laboratorio=self.laboratorio,
        )
        base = {
            "empresa": self.empresa_a,
            "version": self.version_a,
            "tipo": Decision.Tipo.NO_INVERTIR,
            "regla_rango": "Regla de inversión",
            "opcion_mejora": opcion_a,
            "atributo_candidato": atributo_a,
            "solicitud_cribado": solicitud_a,
            "muestra": muestra_a,
        }

        for parent, value in (
            ("version", self.version_b),
            ("opcion_mejora", opcion_b),
            ("atributo_candidato", atributo_b),
            ("solicitud_cribado", solicitud_b),
            ("muestra", muestra_b),
        ):
            with self.subTest(parent=parent):
                before = Decision.objects.count()
                with self.assertRaisesRegex(ValueError, parent):
                    Decision.objects.create(**{**base, parent: value})
                self.assertEqual(Decision.objects.count(), before)


class DecidirCommandTests(DecisionFixtureTestCase):
    def test_command_runs_service_and_prints_summary(self):
        self.crear_opcion()
        output = StringIO()

        call_command(
            "decidir",
            self.producto_a.pk,
            empresa=self.empresa_a.nombre,
            tipo=Decision.Tipo.NO_INVERTIR,
            regla="No invertir con retorno negativo",
            stdout=output,
        )

        decision = Decision.objects.get()
        summary = output.getvalue()
        self.assertIn(f"Decisión {decision.pk}: no_invertir", summary)
        self.assertIn("Regla de rango: No invertir con retorno negativo", summary)
        self.assertIn("Sin solicitud de cribado", summary)
        self.assertIn("Sin muestra", summary)
