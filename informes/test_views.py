"""Behavior tests for owner diagnosis pages and the DatosCol review UI."""

from datetime import date
from unittest import mock

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from informes.models import Aseveracion, EjecucionAnalisis, RevisionInforme
from informes.pipeline import ejecutar_diagnostico, solicitar_diagnostico
from informes.tests import InformesFixtureTestCase
from ontologia.models import VersionOntologia
from investigacion import (
    AcademicResult,
    CandidateCitation,
    CitationVerification,
    ResearchClaim,
    ResearchResult,
)

Usuario = get_user_model()


def fake_research(_question):
    """Return one deterministic cited claim without using the network."""
    return ResearchResult(
        summary="A short research summary.",
        claims=[
            ResearchClaim(
                text="El mezclado distribuye los componentes.",
                citations=[
                    CandidateCitation(
                        title="Estudio de mezclado",
                        doi="10.1000/verified",
                    )
                ],
            )
        ],
    )


def fake_verification(claim):
    canonical = AcademicResult(
        title="Estudio científico de mezclado",
        authors=["A. Researcher"],
        doi=claim.doi,
        abstract="El pasaje confirma la distribución de los componentes.",
        source="Crossref",
        source_url="https://doi.org/" + claim.doi,
        retrieval_date=date.today(),
    )
    return CitationVerification(
        status="verified",
        claim=claim,
        canonical=canonical,
        detail="deterministic test verdict",
    )


class InformesViewsFixtureTestCase(InformesFixtureTestCase):
    def setUp(self):
        super().setUp()
        self.superuser = Usuario.objects.create_superuser(
            username="datoscol-ui",
            password="secreto-4",
            empresa=self.empresa_a,
        )

    def create_queued_revision(self):
        """Build the review graph through the pipeline with fake research."""
        ejecucion = solicitar_diagnostico(self.version_a)
        with mock.patch("informes.pipeline.CitationVerifier") as verifier_class:
            verifier_class.return_value.verify.side_effect = fake_verification
            revision = ejecutar_diagnostico(ejecucion, research=fake_research)
        return revision

    def begin_review(self, revision):
        self.client.force_login(self.superuser)
        response = self.client.post(reverse("review_start", args=[revision.pk]))
        self.assertRedirects(response, reverse("review_detail", args=[revision.pk]))
        revision.refresh_from_db()
        self.assertEqual(revision.estado, RevisionInforme.Estado.EN_REVISION)


class OwnerDiagnosisViewTests(InformesViewsFixtureTestCase):
    def test_owner_trigger_is_idempotent_and_redirects_to_pending_execution(self):
        self.client.force_login(self.user_a)
        url = reverse("solicitar_diagnostico", args=[self.version_a.pk])

        first = self.client.post(url)
        ejecucion = EjecucionAnalisis.objects.get()
        self.assertRedirects(first, reverse("ejecucion_detail", args=[ejecucion.pk]))
        second = self.client.post(url)

        self.assertRedirects(second, reverse("ejecucion_detail", args=[ejecucion.pk]))
        self.assertEqual(EjecucionAnalisis.objects.count(), 1)
        self.assertEqual(ejecucion.estado, EjecucionAnalisis.Estado.PENDIENTE)
        self.assertFalse(RevisionInforme.objects.exists())
        self.version_a.refresh_from_db()
        self.assertEqual(self.version_a.estado, "congelada")

    def test_company_b_cannot_trigger_company_a_version(self):
        self.client.force_login(self.user_b)
        response = self.client.post(
            reverse("solicitar_diagnostico", args=[self.version_a.pk])
        )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(EjecucionAnalisis.objects.exists())

    def test_draft_shows_trigger_and_current_execution_status(self):
        ejecucion = self.create_execution()
        self.client.force_login(self.user_a)
        response = self.client.get(
            reverse("version_detail", args=[self.producto_a.pk])
        )
        self.assertContains(response, "Solicitar análisis")
        self.assertContains(
            response, reverse("solicitar_diagnostico", args=[self.version_a.pk])
        )
        self.assertContains(response, "Pendiente")
        self.assertContains(
            response, reverse("ejecucion_detail", args=[ejecucion.pk])
        )

    def test_owner_status_shows_spanish_state_and_calm_failure_note(self):
        ejecucion = self.create_execution(
            estado=EjecucionAnalisis.Estado.FALLIDA,
            detalle_fallo="operation 1: internal research detail",
        )
        self.client.force_login(self.user_a)
        response = self.client.get(reverse("ejecucion_detail", args=[ejecucion.pk]))
        self.assertContains(response, "Fallida")
        self.assertContains(response, "requiere atención")
        self.assertNotContains(response, "internal research detail")

    def test_execution_detail_shows_recorded_ontology_version_and_date(self):
        original = VersionOntologia.objects.create(
            numero=7,
            estado=VersionOntologia.Estado.ACTIVA,
            cambios="Report ontology.",
        )
        ejecucion = self.create_execution(version_ontologia=original)
        original.estado = VersionOntologia.Estado.RETIRADA
        original.save(update_fields=["estado"])
        VersionOntologia.objects.create(
            numero=8,
            estado=VersionOntologia.Estado.ACTIVA,
            cambios="Later ontology.",
        )
        self.client.force_login(self.user_a)

        response = self.client.get(
            reverse("ejecucion_detail", args=[ejecucion.pk])
        )

        self.assertContains(response, "Versión de ontología: 7")
        self.assertContains(
            response,
            timezone.localtime(original.fecha).strftime("%d/%m/%Y %H:%M"),
        )
        self.assertNotContains(response, "Versión de ontología: 8")

    def test_published_revision_shows_assertions_and_sources_read_only(self):
        revision = self.create_queued_revision()
        revision.estado = RevisionInforme.Estado.PUBLICADA
        revision.save(update_fields=["estado"])
        self.client.force_login(self.user_a)

        response = self.client.get(
            reverse("ejecucion_detail", args=[revision.ejecucion.pk])
        )

        self.assertContains(response, "Publicada")
        self.assertContains(response, "El mezclado distribuye los componentes.")
        self.assertContains(response, "bibliografica")
        self.assertContains(response, "probable")
        self.assertContains(response, "Estudio científico de mezclado")
        self.assertContains(response, "10.1000/verified")
        self.assertNotContains(response, "Editar aseveración")

    def test_unpublished_revision_does_not_show_assertions_to_owner(self):
        revision = self.create_queued_revision()
        self.client.force_login(self.user_a)
        response = self.client.get(
            reverse("ejecucion_detail", args=[revision.ejecucion.pk])
        )
        self.assertNotContains(response, "El mezclado distribuye los componentes.")
        self.assertContains(response, "cuando DatosCol publique")

    def test_company_b_gets_404_for_company_a_execution(self):
        ejecucion = self.create_execution()
        self.client.force_login(self.user_b)
        response = self.client.get(reverse("ejecucion_detail", args=[ejecucion.pk]))
        self.assertEqual(response.status_code, 404)


class DatosColReviewViewTests(InformesViewsFixtureTestCase):
    def test_non_superusers_get_403_on_every_review_url(self):
        revision = self.create_queued_revision()
        revision.transition_to(RevisionInforme.Estado.EN_REVISION)
        aseveracion = revision.ejecucion.aseveraciones.get()
        detail = reverse("review_detail", args=[revision.pk])
        cases = [
            ("get", reverse("review_queue"), {}),
            ("get", detail, {}),
            ("post", reverse("review_start", args=[revision.pk]), {}),
            (
                "post",
                reverse("review_layer", args=[revision.pk, aseveracion.pk]),
                {"capa": "bibliografica", "estado": "verificada"},
            ),
            (
                "post",
                reverse("review_assertion_edit", args=[revision.pk, aseveracion.pk]),
                {"texto": "Texto cambiado", "motivo": "Corrección"},
            ),
            ("post", reverse("review_return", args=[revision.pk]), {"motivo": "Falta"}),
            ("post", reverse("review_publish", args=[revision.pk]), {}),
        ]
        self.client.force_login(self.user_a)
        for method, url, data in cases:
            with self.subTest(url=url):
                response = getattr(self.client, method)(url, data)
                self.assertEqual(response.status_code, 403)
        aseveracion.refresh_from_db()
        revision.refresh_from_db()
        self.assertEqual(aseveracion.texto, "El mezclado distribuye los componentes.")
        self.assertEqual(revision.estado, RevisionInforme.Estado.EN_REVISION)

    def test_queue_lists_en_cola_and_en_revision_most_recent_first(self):
        old = self.create_queued_revision()
        new_execution = self.create_execution(estado=EjecucionAnalisis.Estado.COMPLETADA)
        new = RevisionInforme.objects.create(
            empresa=self.empresa_a,
            ejecucion=new_execution,
            estado=RevisionInforme.Estado.EN_REVISION,
        )
        returned = RevisionInforme.objects.create(
            empresa=self.empresa_a,
            ejecucion=self.create_execution(
                estado=EjecucionAnalisis.Estado.COMPLETADA
            ),
            estado=RevisionInforme.Estado.DEVUELTA,
        )
        self.client.force_login(self.superuser)

        response = self.client.get(reverse("review_queue"))

        self.assertEqual(response.status_code, 200)
        revisions = list(response.context["revisiones"])
        self.assertEqual(revisions, [new, old])
        self.assertNotContains(response, reverse("review_detail", args=[returned.pk]))
        content = response.content.decode()
        self.assertLess(content.index(f"Revisión #{new.pk}"), content.index(f"Revisión #{old.pk}"))

    def test_detail_shows_assertion_evidence_and_three_review_layers(self):
        revision = self.create_queued_revision()
        revision.transition_to(RevisionInforme.Estado.EN_REVISION)
        self.client.force_login(self.superuser)

        response = self.client.get(reverse("review_detail", args=[revision.pk]))

        for text in (
            "El mezclado distribuye los componentes.",
            "bibliografica",
            "probable",
            "Verificada",
            "Estudio científico de mezclado",
            "10.1000/verified",
            "https://doi.org/10.1000/verified",
            "El pasaje confirma la distribución de los componentes.",
            "Revisión bibliográfica",
            "Revisión estructural",
            "Revisión mecanística",
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_detail_renders_verified_https_source_as_clickable_link(self):
        revision = self.create_queued_revision()
        aseveracion = revision.ejecucion.aseveraciones.get()
        source_url = "https://doi.org/10.1000/verified"
        self.client.force_login(self.superuser)

        response = self.client.get(reverse("review_detail", args=[revision.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Verificada")
        self.assertContains(
            response,
            f'<a href="{source_url}">{source_url}</a>',
            html=True,
        )

    def test_detail_does_not_link_javascript_source_url(self):
        revision = self.create_queued_revision()
        aseveracion = revision.ejecucion.aseveraciones.get()
        source_url = "javascript:alert(1)"
        aseveracion.fuente_url = source_url
        aseveracion.save(update_fields=["fuente_url"])
        self.client.force_login(self.superuser)

        response = self.client.get(reverse("review_detail", args=[revision.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, source_url)
        self.assertContains(response, "enlace no disponible")
        self.assertNotContains(response, f'href="{source_url}"')
        aseveracion.refresh_from_db()
        self.assertEqual(aseveracion.fuente_url, source_url)

    def test_detail_does_not_link_data_source_url(self):
        revision = self.create_queued_revision()
        aseveracion = revision.ejecucion.aseveraciones.get()
        source_url = "data:text/plain,hello"
        aseveracion.fuente_url = source_url
        aseveracion.save(update_fields=["fuente_url"])
        self.client.force_login(self.superuser)

        response = self.client.get(reverse("review_detail", args=[revision.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, source_url)
        self.assertContains(response, "enlace no disponible")
        self.assertNotContains(response, f'href="{source_url}"')
        aseveracion.refresh_from_db()
        self.assertEqual(aseveracion.fuente_url, source_url)

    def test_start_review_uses_the_model_transition(self):
        revision = self.create_queued_revision()
        self.begin_review(revision)
        self.assertEqual(revision.estado, RevisionInforme.Estado.EN_REVISION)

    def test_setting_review_layer_persists_selected_status(self):
        revision = self.create_queued_revision()
        self.begin_review(revision)
        aseveracion = revision.ejecucion.aseveraciones.get()

        response = self.client.post(
            reverse("review_layer", args=[revision.pk, aseveracion.pk]),
            {"capa": "bibliografica", "estado": Aseveracion.Revision.OBSERVADA},
        )

        self.assertRedirects(response, reverse("review_detail", args=[revision.pk]))
        aseveracion.refresh_from_db()
        self.assertEqual(
            aseveracion.revision_bibliografica, Aseveracion.Revision.OBSERVADA
        )

    def test_editing_text_requires_motivo_and_changes_nothing(self):
        revision = self.create_queued_revision()
        self.begin_review(revision)
        aseveracion = revision.ejecucion.aseveraciones.get()
        original = aseveracion.texto

        response = self.client.post(
            reverse("review_assertion_edit", args=[revision.pk, aseveracion.pk]),
            {"texto": "Texto corregido", "motivo": ""},
            follow=True,
        )

        self.assertContains(response, "motivo")
        aseveracion.refresh_from_db()
        self.assertEqual(aseveracion.texto, original)
        self.assertEqual(aseveracion.ediciones.count(), 0)

    def test_editing_text_records_previous_text_motivo_and_reviewer(self):
        revision = self.create_queued_revision()
        self.begin_review(revision)
        aseveracion = revision.ejecucion.aseveraciones.get()
        original = aseveracion.texto

        response = self.client.post(
            reverse("review_assertion_edit", args=[revision.pk, aseveracion.pk]),
            {"texto": "Texto corregido", "motivo": "Precisión terminológica"},
        )

        self.assertRedirects(response, reverse("review_detail", args=[revision.pk]))
        aseveracion.refresh_from_db()
        self.assertEqual(aseveracion.texto, "Texto corregido")
        edicion = aseveracion.ediciones.get()
        self.assertEqual(edicion.texto_anterior, original)
        self.assertEqual(edicion.texto_nuevo, "Texto corregido")
        self.assertEqual(edicion.motivo, "Precisión terminológica")
        self.assertEqual(edicion.revisor, self.superuser)
        self.assertIsNotNone(edicion.fecha)

    def test_return_requires_motivo(self):
        revision = self.create_queued_revision()
        self.begin_review(revision)
        response = self.client.post(
            reverse("review_return", args=[revision.pk]), {"motivo": ""}, follow=True
        )
        self.assertContains(response, "motivo")
        revision.refresh_from_db()
        self.assertEqual(revision.estado, RevisionInforme.Estado.EN_REVISION)

    def test_return_sets_devuelta_and_motivo(self):
        revision = self.create_queued_revision()
        self.begin_review(revision)
        response = self.client.post(
            reverse("review_return", args=[revision.pk]),
            {"motivo": "Falta evidencia bibliográfica"},
        )
        self.assertRedirects(response, reverse("review_detail", args=[revision.pk]))
        revision.refresh_from_db()
        self.assertEqual(revision.estado, RevisionInforme.Estado.DEVUELTA)
        self.assertEqual(revision.motivo, "Falta evidencia bibliográfica")

    def test_publish_records_reviewer_and_decision_datetime(self):
        revision = self.create_queued_revision()
        self.begin_review(revision)
        response = self.client.post(reverse("review_publish", args=[revision.pk]))
        self.assertRedirects(response, reverse("review_detail", args=[revision.pk]))
        revision.refresh_from_db()
        self.assertEqual(revision.estado, RevisionInforme.Estado.PUBLICADA)
        self.assertEqual(revision.revisor, self.superuser)
        self.assertIsNotNone(revision.fecha_decision)

    def test_invalid_transition_is_rejected_without_audit_fields(self):
        revision = self.create_queued_revision()
        self.client.force_login(self.superuser)
        response = self.client.post(
            reverse("review_publish", args=[revision.pk]), follow=True
        )
        self.assertContains(response, "transición de estado no es válida")
        revision.refresh_from_db()
        self.assertEqual(revision.estado, RevisionInforme.Estado.EN_COLA)
        self.assertIsNone(revision.revisor)
        self.assertIsNone(revision.fecha_decision)


class ReviewNavigationTests(InformesViewsFixtureTestCase):
    def test_base_header_shows_review_queue_to_superusers_only(self):
        queue_url = reverse("review_queue")
        self.client.force_login(self.superuser)
        self.assertContains(self.client.get(reverse("home")), queue_url)
        self.client.force_login(self.user_a)
        self.assertNotContains(self.client.get(reverse("home"), follow=True), queue_url)
