"""Behavior tests for laboratory validation and tenant isolation."""

import tempfile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse

from cuentas.managers import TenantManager
from informes.models import Aseveracion, EjecucionAnalisis, RevisionInforme
from informes.tests import InformesFixtureTestCase

from .models import Muestra, ResultadoAnalitico

Usuario = get_user_model()


class ValidationFixtureTestCase(InformesFixtureTestCase):
    def create_laboratorio(self):
        from .models import Laboratorio

        return Laboratorio.objects.create(
            nombre="Laboratorio Acreditado",
            alcance="Alimentos y bebidas",
            metodos_acreditados="HPLC y gravimetría",
        )

    def create_muestra(self, **overrides):
        from .models import Muestra

        values = {
            "empresa": self.empresa_a,
            "version": self.version_a,
            "lote": "LOTE-A-001",
            "laboratorio": self.create_laboratorio(),
        }
        values.update(overrides)
        return Muestra.objects.create(**values)

    def setUp(self):
        super().setUp()
        self.superuser = Usuario.objects.create_superuser(
            username="datoscol-validacion",
            password="secreto-4",
            empresa=self.empresa_a,
        )
        self.staff = Usuario.objects.create_user(
            username="staff-validacion",
            password="secreto-5",
            empresa=self.empresa_a,
            is_staff=True,
        )
        permissions = Permission.objects.filter(content_type__app_label="validacion")
        self.staff.user_permissions.add(*permissions)


class ValidationModelTests(ValidationFixtureTestCase):
    def test_muestra_is_tenant_scoped_and_validates_parent_empresa(self):
        from .models import Laboratorio, Muestra

        muestra = self.create_muestra()

        self.assertFalse(Muestra._meta.get_field("empresa").null)
        self.assertIsInstance(Muestra.objects, TenantManager)
        self.assertFalse(hasattr(Laboratorio, "empresa"))
        self.assertEqual(muestra.estado, Muestra.Estado.SOLICITADA)
        self.assertEqual(list(Muestra.objects.for_user(self.user_a)), [muestra])
        self.assertFalse(Muestra.objects.for_user(self.user_b).exists())

        before = Muestra.objects.count()
        with self.assertRaisesRegex(ValueError, "empresa"):
            Muestra.objects.create(
                empresa=self.empresa_a,
                version=self.version_b,
                lote="LOTE-INTRUSO",
                laboratorio=muestra.laboratorio,
            )
        self.assertEqual(Muestra.objects.count(), before)

    def test_muestra_transitions_follow_the_ordered_lifecycle(self):
        from .models import Muestra

        muestra = self.create_muestra()
        with self.assertRaisesRegex(ValueError, "transición"):
            muestra.transition_to(Muestra.Estado.INFORME_CARGADO)
        muestra.refresh_from_db()
        self.assertEqual(muestra.estado, Muestra.Estado.SOLICITADA)

        muestra.transition_to(Muestra.Estado.ENVIADA)
        muestra.transition_to(Muestra.Estado.INFORME_CARGADO)
        muestra.transition_to(Muestra.Estado.VERIFICADO)
        muestra.refresh_from_db()
        self.assertEqual(muestra.estado, Muestra.Estado.VERIFICADO)
        self.assertIsNotNone(muestra.fecha_envio)

    def test_resultado_is_tenant_scoped_measured_and_parent_validated(self):
        from .models import ResultadoAnalitico

        muestra = self.create_muestra()
        resultado = ResultadoAnalitico.objects.create(
            empresa=self.empresa_a,
            muestra=muestra,
            analito="Cafeína",
            valor="12.500",
            unidad="mg/100 g",
            metodo="HPLC",
            procedencia="declarada",
        )

        self.assertFalse(ResultadoAnalitico._meta.get_field("empresa").null)
        self.assertIsInstance(ResultadoAnalitico.objects, TenantManager)
        self.assertEqual(
            resultado.procedencia, ResultadoAnalitico.Procedencia.MEDIDA
        )
        self.assertEqual(
            list(ResultadoAnalitico.objects.for_user(self.user_a)), [resultado]
        )
        self.assertFalse(ResultadoAnalitico.objects.for_user(self.user_b).exists())

        before = ResultadoAnalitico.objects.count()
        with self.assertRaisesRegex(ValueError, "empresa"):
            ResultadoAnalitico.objects.create(
                empresa=self.empresa_b,
                muestra=muestra,
                analito="Cafeína",
                valor="1",
                unidad="mg",
                metodo="HPLC",
            )
        self.assertEqual(ResultadoAnalitico.objects.count(), before)


class LabAdminActionTests(ValidationFixtureTestCase):
    def setUp(self):
        super().setUp()
        self.media_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.media_directory.cleanup)
        media_override = override_settings(MEDIA_ROOT=self.media_directory.name)
        media_override.enable()
        self.addCleanup(media_override.disable)
        self.muestra = self.create_muestra()
        self.muestra.transition_to(Muestra.Estado.ENVIADA)

    def upload_url(self):
        return reverse(
            "admin:validacion_muestra_cargar_informe", args=[self.muestra.pk]
        )

    def result_url(self):
        return reverse(
            "admin:validacion_muestra_registrar_resultado",
            args=[self.muestra.pk],
        )

    @staticmethod
    def pdf_file():
        return SimpleUploadedFile(
            "informe.pdf", b"%PDF-1.4\nInforme de laboratorio",
            content_type="application/pdf",
        )

    def result_data(self, **overrides):
        data = {
            "analito": "Cafeína",
            "valor": "12.5",
            "unidad": "mg/100 g",
            "metodo": "HPLC",
            "tipo_ejecucion": EjecucionAnalisis.Tipo.COMPOSICION,
        }
        data.update(overrides)
        return data

    def test_pdf_upload_accepts_pdf_and_loads_report(self):
        self.client.force_login(self.superuser)

        response = self.client.post(self.upload_url(), {"archivo": self.pdf_file()})

        self.assertEqual(response.status_code, 302)
        self.muestra.refresh_from_db()
        self.assertEqual(self.muestra.estado, Muestra.Estado.INFORME_CARGADO)
        self.assertTrue(self.muestra.informe_pdf.name.startswith("informes-laboratorio/"))
        with self.muestra.informe_pdf.open("rb") as uploaded:
            self.assertTrue(uploaded.read().startswith(b"%PDF-"))

    def test_pdf_upload_rejects_non_pdf_without_changing_muestra(self):
        self.client.force_login(self.superuser)
        invalid_files = (
            SimpleUploadedFile(
                "informe.txt", b"%PDF-1.4", content_type="application/pdf"
            ),
            SimpleUploadedFile(
                "informe.pdf", b"No es un PDF", content_type="text/plain"
            ),
        )

        for uploaded in invalid_files:
            with self.subTest(filename=uploaded.name):
                response = self.client.post(self.upload_url(), {"archivo": uploaded})
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "PDF")
                self.muestra.refresh_from_db()
                self.assertEqual(self.muestra.estado, Muestra.Estado.ENVIADA)
                self.assertFalse(self.muestra.informe_pdf)

    def test_measured_result_creates_confirmed_claim_and_queued_review(self):
        self.muestra.transition_to(Muestra.Estado.INFORME_CARGADO)
        self.client.force_login(self.superuser)

        response = self.client.post(self.result_url(), self.result_data())

        self.assertEqual(response.status_code, 302)
        resultado = ResultadoAnalitico.objects.get()
        self.assertEqual(resultado.empresa, self.empresa_a)
        self.assertEqual(resultado.muestra, self.muestra)
        self.assertEqual(resultado.analito, "Cafeína")
        self.assertEqual(str(resultado.valor), "12.500000")
        self.assertEqual(resultado.procedencia, ResultadoAnalitico.Procedencia.MEDIDA)
        aseveracion = Aseveracion.objects.get()
        self.assertEqual(aseveracion.procedencia, Aseveracion.Procedencia.MEDIDA)
        self.assertEqual(aseveracion.certeza, Aseveracion.Certeza.CONFIRMADA)
        self.assertEqual(aseveracion.ejecucion.version, self.version_a)
        self.assertEqual(
            aseveracion.ejecucion.tipo, EjecucionAnalisis.Tipo.COMPOSICION
        )
        self.assertIn("Cafeína", aseveracion.texto)
        self.assertIn("LOTE-A-001", aseveracion.texto)
        revision = RevisionInforme.objects.get()
        self.assertEqual(revision.ejecucion, aseveracion.ejecucion)
        self.assertEqual(revision.estado, RevisionInforme.Estado.EN_COLA)
        self.muestra.refresh_from_db()
        self.assertEqual(self.muestra.estado, Muestra.Estado.VERIFICADO)

    def test_measured_result_reuses_matching_analysis_execution(self):
        self.muestra.transition_to(Muestra.Estado.INFORME_CARGADO)
        existing = EjecucionAnalisis.objects.create(
            empresa=self.empresa_a,
            version=self.version_a,
            tipo=EjecucionAnalisis.Tipo.ATRIBUTOS,
            estado=EjecucionAnalisis.Estado.COMPLETADA,
        )
        self.client.force_login(self.superuser)

        response = self.client.post(
            self.result_url(),
            self.result_data(tipo_ejecucion=EjecucionAnalisis.Tipo.ATRIBUTOS),
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(EjecucionAnalisis.objects.count(), 1)
        aseveracion = Aseveracion.objects.get()
        self.assertEqual(aseveracion.ejecucion, existing)
        self.assertEqual(RevisionInforme.objects.get().ejecucion, existing)

    def test_lab_actions_are_superuser_only_and_reject_changes(self):
        self.client.force_login(self.staff)

        forbidden_upload = self.client.post(
            self.upload_url(), {"archivo": self.pdf_file()}
        )

        self.assertEqual(forbidden_upload.status_code, 403)
        self.muestra.refresh_from_db()
        self.assertEqual(self.muestra.estado, Muestra.Estado.ENVIADA)
        self.assertFalse(self.muestra.informe_pdf)

        self.muestra.transition_to(Muestra.Estado.INFORME_CARGADO)
        forbidden_result = self.client.post(self.result_url(), self.result_data())
        self.assertEqual(forbidden_result.status_code, 403)
        self.assertFalse(ResultadoAnalitico.objects.exists())
        self.assertFalse(Aseveracion.objects.exists())
        self.assertFalse(RevisionInforme.objects.exists())
        self.muestra.refresh_from_db()
        self.assertEqual(self.muestra.estado, Muestra.Estado.INFORME_CARGADO)

    def test_laboratory_registry_is_superuser_only(self):
        changelist = reverse("admin:validacion_laboratorio_changelist")
        add = reverse("admin:validacion_laboratorio_add")
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(changelist).status_code, 403)
        self.assertEqual(self.client.get(add).status_code, 403)

        self.client.force_login(self.superuser)
        self.assertEqual(self.client.get(changelist).status_code, 200)
        response = self.client.post(
            add,
            {
                "nombre": "Laboratorio Nuevo",
                "alcance": "Bebidas",
                "metodos_acreditados": "Espectrofotometría",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            self.create_laboratorio().__class__.objects.filter(
                nombre="Laboratorio Nuevo"
            ).exists()
        )

    def test_superuser_can_request_muestra_directly_from_admin(self):
        laboratorio = self.create_laboratorio()
        self.client.force_login(self.superuser)

        response = self.client.post(
            reverse("admin:validacion_muestra_add"),
            {
                "empresa": self.empresa_a.pk,
                "version": self.version_a.pk,
                "lote": "LOTE-DIRECTO",
                "laboratorio": laboratorio.pk,
                "fecha_envio": "",
            },
        )

        self.assertEqual(response.status_code, 302)
        muestra = Muestra.objects.get(lote="LOTE-DIRECTO")
        self.assertEqual(muestra.empresa, self.empresa_a)
        self.assertEqual(muestra.estado, Muestra.Estado.SOLICITADA)


class OwnerValidationViewTests(ValidationFixtureTestCase):
    def setUp(self):
        super().setUp()
        self.media_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.media_directory.cleanup)
        media_override = override_settings(MEDIA_ROOT=self.media_directory.name)
        media_override.enable()
        self.addCleanup(media_override.disable)
        self.muestra = self.create_muestra()
        self.muestra_b = self.create_muestra(
            empresa=self.empresa_b,
            version=self.version_b,
            lote="LOTE-B-PRIVADO",
        )
        self.muestra_cargada = self.create_muestra(
            lote="LOTE-CON-INFORME",
            estado=Muestra.Estado.INFORME_CARGADO,
        )
        self.muestra_cargada.informe_pdf.save(
            "informe-a.pdf", ContentFile(b"%PDF-1.4\nInforme"), save=True
        )

    def test_owner_view_lists_only_own_samples_lab_lot_state_and_report(self):
        self.client.force_login(self.user_a)

        response = self.client.get(reverse("validacion_muestras"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.muestra.laboratorio.nombre)
        self.assertContains(response, "LOTE-A-001")
        self.assertContains(response, "LOTE-CON-INFORME")
        self.assertContains(response, "Solicitada")
        self.assertContains(response, "Informe cargado")
        self.assertNotContains(response, "LOTE-B-PRIVADO")
        self.assertContains(
            response,
            reverse("validacion_muestra_informe", args=[self.muestra_cargada.pk]),
        )
        self.assertNotContains(
            response, reverse("validacion_muestra_informe", args=[self.muestra.pk])
        )

    def test_owner_can_download_the_loaded_report(self):
        self.client.force_login(self.user_a)

        response = self.client.get(
            reverse("validacion_muestra_informe", args=[self.muestra_cargada.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(b"".join(response.streaming_content).startswith(b"%PDF-"))

    def test_company_b_gets_404_for_company_a_sample_and_report(self):
        self.client.force_login(self.user_b)

        detail = self.client.get(
            reverse("validacion_muestra_detail", args=[self.muestra.pk])
        )
        report = self.client.get(
            reverse("validacion_muestra_informe", args=[self.muestra_cargada.pk])
        )

        self.assertEqual(detail.status_code, 404)
        self.assertEqual(report.status_code, 404)

    def test_anonymous_user_is_redirected_to_login(self):
        urls = (
            reverse("validacion_muestras"),
            reverse("validacion_muestra_detail", args=[self.muestra.pk]),
            reverse("validacion_muestra_informe", args=[self.muestra_cargada.pk]),
        )
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertRedirects(response, f"{reverse('login')}?next={url}")
