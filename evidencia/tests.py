"""Behavior tests for evidence sheets, PDFs and their access gates."""

import subprocess
from datetime import date
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.urls import reverse
from django.utils import timezone

from cuentas.managers import TenantManager
from informes.models import Aseveracion, EjecucionAnalisis, RevisionInforme
from informes.pipeline import ejecutar_diagnostico, solicitar_diagnostico
from informes.tests import InformesFixtureTestCase
from investigacion import ResearchClaim, ResearchResult
from ontologia.models import VersionOntologia

from .models import FichaEvidencia

Usuario = get_user_model()


def fake_research(_question):
    """Return one deterministic claim without citations or network access."""
    return ResearchResult(
        summary="Resumen de prueba.",
        claims=[
            ResearchClaim(
                text="El mezclado conserva los compuestos de interés.",
            )
        ],
    )


def pdf_text(pdf_bytes):
    """Extract rendered PDF text with the host's Poppler installation."""
    result = subprocess.run(
        ["pdftotext", "-", "-"],
        input=pdf_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    return " ".join(result.stdout.decode("utf-8").split())


class FichaFixtureTestCase(InformesFixtureTestCase):
    """A published revision and its evidence sheet, built via the pipeline."""

    def setUp(self):
        super().setUp()
        self.superuser = Usuario.objects.create_superuser(
            username="datoscol-evidencia",
            password="secreto-4",
            empresa=self.empresa_a,
        )
        self.operacion_a.datos_aproximados = True
        self.operacion_a.save(update_fields=["datos_aproximados"])
        ejecucion = solicitar_diagnostico(self.version_a)
        with mock.patch("informes.pipeline.run_research") as live_research:
            self.revision = ejecutar_diagnostico(
                ejecucion, research=fake_research
            )
        live_research.assert_not_called()
        self.assertion = ejecucion.aseveraciones.get()
        self.assertion.certeza = Aseveracion.Certeza.PROBABLE
        self.assertion.save(update_fields=["certeza"])
        self.revision.transition_to(RevisionInforme.Estado.EN_REVISION)
        self.revision.transition_to(RevisionInforme.Estado.PUBLICADA)
        self.revision.revisor = self.superuser
        self.revision.fecha_decision = timezone.now()
        self.revision.save(update_fields=["revisor", "fecha_decision"])
        self.ficha = FichaEvidencia.objects.create(
            empresa=self.empresa_a,
            revision=self.revision,
        )

    def approve(self):
        self.ficha.approve(self.superuser)
        self.ficha.refresh_from_db()


class FichaModelTests(FichaFixtureTestCase):
    def test_ficha_requires_a_published_revision_from_the_same_company(self):
        ejecucion = self.create_execution()
        en_cola = RevisionInforme.objects.create(
            **self.revision_kwargs(ejecucion)
        )
        before = FichaEvidencia.objects.count()
        with self.assertRaisesRegex(ValueError, "publicada"):
            FichaEvidencia.objects.create(
                empresa=self.empresa_a,
                revision=en_cola,
            )
        self.assertEqual(FichaEvidencia.objects.count(), before)

        ejecucion_b = self.create_execution(
            empresa=self.empresa_b,
            version=self.version_b,
        )
        revision_b = RevisionInforme.objects.create(
            empresa=self.empresa_b,
            ejecucion=ejecucion_b,
            estado=RevisionInforme.Estado.PUBLICADA,
        )
        with self.assertRaisesRegex(ValueError, "empresa"):
            FichaEvidencia.objects.create(
                empresa=self.empresa_a,
                revision=revision_b,
            )
        self.assertEqual(FichaEvidencia.objects.count(), before)

    def test_company_b_cannot_read_or_alter_company_a_ficha(self):
        field = FichaEvidencia._meta.get_field("empresa")
        self.assertFalse(field.null)
        self.assertIsInstance(FichaEvidencia.objects, TenantManager)
        scoped = FichaEvidencia.objects.for_user(self.user_b)
        with self.assertRaises(FichaEvidencia.DoesNotExist):
            scoped.get(pk=self.ficha.pk)
        self.assertEqual(scoped.filter(pk=self.ficha.pk).update(color_primario="#000000"), 0)
        self.assertEqual(scoped.filter(pk=self.ficha.pk).delete(), (0, {}))
        with self.assertRaisesRegex(ValueError, "empresa"):
            scoped.create(empresa=self.empresa_a, revision=self.revision)
        self.ficha.refresh_from_db()
        self.assertEqual(self.ficha.color_primario, "#4A5568")

    def test_only_the_specified_state_transitions_are_allowed(self):
        with self.assertRaisesRegex(ValueError, "transición"):
            self.ficha.transition_to(FichaEvidencia.Estado.SUSPENDIDA_INVALIDACION)
        self.ficha.refresh_from_db()
        self.assertEqual(self.ficha.estado, FichaEvidencia.Estado.EN_REVISION)

        self.ficha.transition_to(FichaEvidencia.Estado.APROBADA_VIGENTE)
        self.ficha.transition_to(FichaEvidencia.Estado.SUSPENDIDA_INVALIDACION)
        self.ficha.refresh_from_db()
        self.assertEqual(
            self.ficha.estado, FichaEvidencia.Estado.SUSPENDIDA_INVALIDACION
        )

        otra = FichaEvidencia.objects.create(
            empresa=self.empresa_a,
            revision=self.revision,
            estado=FichaEvidencia.Estado.APROBADA_VIGENTE,
        )
        otra.transition_to(FichaEvidencia.Estado.SUSTITUIDA)
        otra.refresh_from_db()
        self.assertEqual(otra.estado, FichaEvidencia.Estado.SUSTITUIDA)


class EvidencePDFTests(FichaFixtureTestCase):
    def test_pdf_contains_claim_evidence_together_and_footer_stamps(self):
        from evidencia.services import render_ficha_pdf

        self.approve()
        rendered = render_ficha_pdf(self.ficha)

        self.assertTrue(rendered.startswith(b"%PDF-"))
        text = pdf_text(rendered)
        self.assertIn("El mezclado conserva los compuestos de interés.", text)
        self.assertIn(
            "Contenido estimado a partir de bibliografía. Certeza probable. "
            "Análisis del lote pendiente. Etapa aproximada.",
            text,
        )
        self.assertIn("Versión del producto: 1", text)
        self.assertIn(f"Revisión aprobada: #{self.revision.pk}", text)
        self.assertIn(f"Fecha: {timezone.localdate():%d/%m/%Y}", text)

    def test_pdf_footer_keeps_the_execution_ontology_version(self):
        from evidencia.services import render_ficha_pdf

        original = VersionOntologia.objects.create(
            numero=7,
            estado=VersionOntologia.Estado.ACTIVA,
            cambios="Evidence ontology.",
        )
        ejecucion = self.revision.ejecucion
        ejecucion.version_ontologia = original
        ejecucion.save(update_fields=["version_ontologia"])
        original.estado = VersionOntologia.Estado.RETIRADA
        original.save(update_fields=["estado"])
        VersionOntologia.objects.create(
            numero=8,
            estado=VersionOntologia.Estado.ACTIVA,
            cambios="Later ontology.",
        )
        self.approve()

        text = pdf_text(render_ficha_pdf(self.ficha))

        self.assertIn("Versión de ontología: 7", text)
        self.assertNotIn("Versión de ontología: 8", text)

    def test_pdf_excludes_discarded_assertions(self):
        from evidencia.services import render_ficha_pdf

        self.create_assertion(
            self.revision.ejecucion,
            texto="Esta afirmación descartada no debe aparecer.",
            certeza=Aseveracion.Certeza.DESCARTADA,
        )
        self.approve()

        text = pdf_text(render_ficha_pdf(self.ficha))

        self.assertNotIn("Esta afirmación descartada no debe aparecer.", text)
        self.assertIn("El mezclado conserva los compuestos de interés.", text)

    def test_pdf_contains_only_assertions_from_the_linked_revision(self):
        from evidencia.services import render_ficha_pdf

        other_execution = self.create_execution(
            estado=EjecucionAnalisis.Estado.COMPLETADA
        )
        self.create_assertion(
            other_execution,
            texto="Esta afirmación pertenece a otra revisión.",
        )
        self.approve()

        text = pdf_text(render_ficha_pdf(self.ficha))

        self.assertNotIn("Esta afirmación pertenece a otra revisión.", text)
        self.assertIn("El mezclado conserva los compuestos de interés.", text)

    def test_mandatory_legends_survive_every_branding_color(self):
        from evidencia.services import render_ficha_html, render_ficha_pdf

        legends = (
            "Las afirmaciones deben interpretarse junto con su procedencia, "
            "certeza y condiciones aplicables.",
            "La certeza indica el grado de respaldo disponible; no sustituye "
            "la validación analítica del lote.",
            "Las aseveraciones descartadas no forman parte de esta ficha.",
        )
        self.approve()
        for color in ("#102030", "#A0B0C0"):
            with self.subTest(color=color):
                self.ficha.color_primario = color
                self.ficha.save(update_fields=["color_primario"])
                html = render_ficha_html(self.ficha)
                self.assertIn(color, html)
                for legend in legends:
                    self.assertIn(legend, html)

        text = pdf_text(render_ficha_pdf(self.ficha))
        for legend in legends:
            self.assertIn(legend, text)


class EvidenceDownloadTests(FichaFixtureTestCase):
    def test_download_requires_approval_and_suspension_locks_it(self):
        self.client.force_login(self.user_a)
        url = reverse("ficha_evidencia_download", args=[self.ficha.pk])

        pending = self.client.get(url)
        self.assertEqual(pending.status_code, 403)
        self.assertContains(
            pending, "La ficha todavía no está aprobada para descarga.", status_code=403
        )

        self.approve()
        self.ficha.suspend()
        suspended = self.client.get(url)
        self.assertEqual(suspended.status_code, 410)
        self.assertContains(
            suspended,
            "Esta ficha ha sido suspendida y ya no es válida para distribución.",
            status_code=410,
        )
        self.ficha.refresh_from_db()
        self.assertIsNone(self.ficha.fecha_primera_descarga)

    def test_first_successful_download_records_its_date_only_once(self):
        self.approve()
        self.client.force_login(self.user_a)
        url = reverse("ficha_evidencia_download", args=[self.ficha.pk])

        first = self.client.get(url)

        self.assertEqual(first.status_code, 200)
        self.assertEqual(first["Content-Type"], "application/pdf")
        self.assertTrue(first.content.startswith(b"%PDF-"))
        self.ficha.refresh_from_db()
        self.assertIsNotNone(self.ficha.fecha_primera_descarga)
        first_date = self.ficha.fecha_primera_descarga

        second = self.client.get(url)
        self.assertEqual(second.status_code, 200)
        self.ficha.refresh_from_db()
        self.assertEqual(self.ficha.fecha_primera_descarga, first_date)

    def test_company_b_gets_404_for_company_a_ficha(self):
        self.approve()
        self.client.force_login(self.user_b)

        response = self.client.get(
            reverse("ficha_evidencia_download", args=[self.ficha.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_anonymous_user_is_redirected_to_login(self):
        url = reverse("ficha_evidencia_download", args=[self.ficha.pk])

        response = self.client.get(url)

        self.assertRedirects(response, f"{reverse('login')}?next={url}")


class EvidenceAdminActionTests(FichaFixtureTestCase):
    def setUp(self):
        super().setUp()
        self.staff = Usuario.objects.create_user(
            username="staff-evidencia",
            password="secreto-5",
            empresa=self.empresa_a,
            is_staff=True,
        )
        permissions = Permission.objects.filter(content_type__app_label="evidencia")
        self.staff.user_permissions.add(*permissions)
        self.changelist = reverse("admin:evidencia_fichaevidencia_changelist")

    def post_action(self, action):
        return self.client.post(
            self.changelist,
            {"action": action, "_selected_action": [str(self.ficha.pk)]},
        )

    def test_approval_is_superuser_only_and_records_audit_fields(self):
        self.client.force_login(self.staff)
        forbidden = self.post_action("aprobar_fichas")
        self.assertEqual(forbidden.status_code, 403)
        self.ficha.refresh_from_db()
        self.assertEqual(self.ficha.estado, FichaEvidencia.Estado.EN_REVISION)
        self.assertIsNone(self.ficha.aprobada_por)
        self.assertIsNone(self.ficha.fecha_aprobacion)

        self.client.force_login(self.superuser)
        approved = self.post_action("aprobar_fichas")
        self.assertEqual(approved.status_code, 302)
        self.ficha.refresh_from_db()
        self.assertEqual(self.ficha.estado, FichaEvidencia.Estado.APROBADA_VIGENTE)
        self.assertEqual(self.ficha.aprobada_por, self.superuser)
        self.assertIsNotNone(self.ficha.fecha_aprobacion)

    def test_suspension_is_superuser_only_and_locks_the_ficha(self):
        self.approve()
        self.client.force_login(self.staff)
        forbidden = self.post_action("suspender_fichas")
        self.assertEqual(forbidden.status_code, 403)
        self.ficha.refresh_from_db()
        self.assertEqual(self.ficha.estado, FichaEvidencia.Estado.APROBADA_VIGENTE)

        self.client.force_login(self.superuser)
        suspended = self.post_action("suspender_fichas")
        self.assertEqual(suspended.status_code, 302)
        self.ficha.refresh_from_db()
        self.assertEqual(
            self.ficha.estado, FichaEvidencia.Estado.SUSPENDIDA_INVALIDACION
        )
