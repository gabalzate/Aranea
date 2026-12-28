"""Tests for the diagnosis pipeline and its tenant-scoped command."""

from datetime import date
from decimal import Decimal
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError

from informes.models import Aseveracion, EjecucionAnalisis, RevisionInforme
from informes.tests import InformesFixtureTestCase
from ontologia.models import VersionOntologia
from investigacion import (
    AcademicResult,
    CandidateCitation,
    CitationClaim,
    CitationVerification,
    EgressAction,
    EgressDecision,
    ResearchClaim,
    ResearchPlan,
    ResearchResult,
    ResearchRunResult,
    StepCheckpoint,
)
from productos.models import Ingrediente, Operacion, Version


def research_result(text, doi):
    return ResearchResult(
        summary="A short research summary.",
        claims=[
            ResearchClaim(
                text=text,
                citations=[CandidateCitation(title=text, doi=doi)],
            )
        ],
    )


def runner_research_result(text, *, input_tokens, output_tokens):
    """Return the runner's public result shape with captured token usage."""
    return ResearchRunResult(
        task_id="diagnostico-test",
        plan=ResearchPlan(sub_questions=["A scientific sub-question"]),
        searches=[],
        synthesis=ResearchResult(
            summary="Summary",
            claims=[ResearchClaim(text=text)],
        ),
        verifications=[],
        checkpoints=[
            StepCheckpoint(
                task_id="diagnostico-test",
                step="sintesis",
                status="completed",
                prompt_version="research-v1",
                token_usage={
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                },
            )
        ],
    )


def verification_for(claim):
    verified = claim.doi == "10.1000/verified"
    canonical = AcademicResult(
        title="Authoritative mixing study",
        authors=["A. Researcher"],
        doi=claim.doi,
        abstract="A source-backed passage about the operation.",
        source="Crossref",
        source_url="https://doi.org/" + claim.doi,
        retrieval_date=date.today(),
    )
    return CitationVerification(
        status="verified" if verified else "mismatch",
        claim=claim,
        canonical=canonical,
        detail="deterministic test verdict",
    )


class DiagnosisPipelineTests(InformesFixtureTestCase):
    def setUp(self):
        super().setUp()
        Ingrediente.objects.create(
            nombre="Cacao",
            cantidad=70,
            unidad="%",
            proveedor="Proveedor Secreto",
            version=self.version_a,
            empresa=self.empresa_a,
        )

    def test_request_freezes_version_and_creates_one_pending_execution(self):
        from informes.pipeline import solicitar_diagnostico

        ejecucion = solicitar_diagnostico(self.version_a, origen="evaluacion")

        self.version_a.refresh_from_db()
        self.assertEqual(self.version_a.estado, Version.Estado.CONGELADA)
        self.assertEqual(ejecucion.estado, EjecucionAnalisis.Estado.PENDIENTE)
        self.assertEqual(ejecucion.tipo, EjecucionAnalisis.Tipo.DIAGNOSTICO)
        self.assertEqual(ejecucion.origen, "evaluacion")
        self.assertEqual(ejecucion.version, self.version_a)
        self.assertEqual(ejecucion.empresa, self.empresa_a)
        self.assertEqual(EjecucionAnalisis.objects.count(), 1)

    def test_duplicate_request_returns_the_same_execution(self):
        from informes.pipeline import solicitar_diagnostico

        first = solicitar_diagnostico(self.version_a)
        second = solicitar_diagnostico(self.version_a, origen="demo")

        self.assertEqual(second.pk, first.pk)
        self.assertEqual(EjecucionAnalisis.objects.count(), 1)
        self.assertEqual(second.origen, first.origen)

    def test_failed_request_retries_the_same_frozen_version(self):
        from informes.pipeline import solicitar_diagnostico

        first = solicitar_diagnostico(self.version_a)
        first.estado = EjecucionAnalisis.Estado.FALLIDA
        first.save(update_fields=["estado"])

        retry = solicitar_diagnostico(self.version_a)

        self.assertNotEqual(retry.pk, first.pk)
        self.assertEqual(retry.version, self.version_a)
        self.assertEqual(retry.estado, EjecucionAnalisis.Estado.PENDIENTE)
        self.version_a.refresh_from_db()
        self.assertEqual(self.version_a.estado, Version.Estado.CONGELADA)

    def test_request_rolls_back_freeze_when_execution_creation_fails(self):
        from informes.pipeline import solicitar_diagnostico

        with mock.patch.object(
            EjecucionAnalisis.objects,
            "create",
            side_effect=RuntimeError("database unavailable"),
        ):
            with self.assertRaisesRegex(RuntimeError, "database unavailable"):
                solicitar_diagnostico(self.version_a)

        self.version_a.refresh_from_db()
        self.assertEqual(self.version_a.estado, Version.Estado.BORRADOR)
        self.assertFalse(EjecucionAnalisis.objects.exists())

    def test_execution_stores_verified_claims_and_queues_review(self):
        from informes.pipeline import ejecutar_diagnostico, solicitar_diagnostico

        first = Operacion.objects.create(
            tipo="Heating",
            descripcion="first generic operation",
            orden=1,
            version=self.version_a,
            empresa=self.empresa_a,
        )
        self.operacion_a.tipo = "Mixing"
        self.operacion_a.descripcion = (
            "Producto A and Empresa Alfa use Proveedor Secreto during "
            "the second generic operation"
        )
        self.operacion_a.orden = 2
        self.operacion_a.save()
        questions = []

        def fake_research(question):
            questions.append(question)
            if len(questions) == 1:
                return research_result("Heat changes the matrix.", "10.1000/verified")
            return research_result("Mixing changes the matrix.", "10.1000/mismatch")

        ejecucion = solicitar_diagnostico(self.version_a)
        with mock.patch("informes.pipeline.CitationVerifier") as verifier_class:
            verifier_class.return_value.verify.side_effect = verification_for
            revision = ejecutar_diagnostico(ejecucion, research=fake_research)

        ejecucion.refresh_from_db()
        self.assertEqual(ejecucion.estado, EjecucionAnalisis.Estado.COMPLETADA)
        self.assertEqual(ejecucion.intentos, 1)
        self.assertEqual(len(questions), 2)
        self.assertIn("first generic operation", questions[0])
        self.assertIn("second generic operation", questions[1])
        for private_name in ("Producto A", "Empresa Alfa", "Proveedor Secreto", "70 %"):
            self.assertNotIn(private_name, " ".join(questions))

        assertions = list(ejecucion.aseveraciones.order_by("pk"))
        self.assertEqual(len(assertions), 2)
        self.assertEqual(assertions[0].operacion, first)
        self.assertEqual(assertions[1].operacion, self.operacion_a)
        self.assertEqual(assertions[0].procedencia, "bibliografica")
        self.assertEqual(assertions[0].verificacion, "verified")
        self.assertEqual(assertions[0].certeza, Aseveracion.Certeza.PROBABLE)
        self.assertEqual(assertions[0].fuente_doi, "10.1000/verified")
        self.assertEqual(assertions[0].fuente_titulo, "Authoritative mixing study")
        self.assertEqual(
            assertions[0].fuente_url, "https://doi.org/10.1000/verified"
        )
        self.assertEqual(
            assertions[0].fuente_pasaje,
            "A source-backed passage about the operation.",
        )
        self.assertEqual(assertions[1].verificacion, "mismatch")
        self.assertEqual(assertions[1].certeza, Aseveracion.Certeza.HIPOTESIS)
        for assertion in assertions:
            self.assertEqual(assertion.empresa, self.empresa_a)
            self.assertEqual(assertion.revision_bibliografica, "pendiente")
        self.assertEqual(revision.estado, RevisionInforme.Estado.EN_COLA)
        self.assertEqual(revision.ejecucion, ejecucion)
        self.assertEqual(revision.empresa, self.empresa_a)

    def test_execution_records_active_ontology_version_and_preserves_it(self):
        from informes.pipeline import ejecutar_diagnostico, solicitar_diagnostico

        original = VersionOntologia.objects.create(
            numero=1,
            estado=VersionOntologia.Estado.ACTIVA,
            cambios="Initial certified ontology.",
        )
        ejecucion = solicitar_diagnostico(self.version_a)

        ejecutar_diagnostico(
            ejecucion,
            research=lambda _question: ResearchResult(
                summary="Summary", claims=[]
            ),
        )

        ejecucion.refresh_from_db()
        self.assertEqual(ejecucion.version_ontologia, original)
        original.estado = VersionOntologia.Estado.RETIRADA
        original.save(update_fields=["estado"])
        VersionOntologia.objects.create(
            numero=2,
            estado=VersionOntologia.Estado.ACTIVA,
            cambios="Later certified ontology.",
        )
        ejecucion.refresh_from_db()
        self.assertEqual(ejecucion.version_ontologia, original)

    def test_execution_without_active_ontology_version_stores_none(self):
        from informes.pipeline import ejecutar_diagnostico, solicitar_diagnostico

        ejecucion = solicitar_diagnostico(self.version_a)
        ejecutar_diagnostico(
            ejecucion,
            research=lambda _question: ResearchResult(
                summary="Summary", claims=[]
            ),
        )

        ejecucion.refresh_from_db()
        self.assertIsNone(ejecucion.version_ontologia)
        self.assertEqual(ejecucion.estado, EjecucionAnalisis.Estado.COMPLETADA)

    def test_execution_resolves_missing_supporting_passage(self):
        from informes.pipeline import ejecutar_diagnostico, solicitar_diagnostico

        def verification_without_passage(claim):
            verification = verification_for(claim)
            verification.canonical.abstract = ""
            return verification

        ejecucion = solicitar_diagnostico(self.version_a)
        with (
            mock.patch("informes.pipeline.CitationVerifier") as verifier_class,
            mock.patch(
                "informes.pipeline.resolver_pasaje",
                return_value="A resolved source-backed passage.",
                create=True,
            ) as resolver,
        ):
            verifier_class.return_value.verify.side_effect = (
                verification_without_passage
            )
            ejecutar_diagnostico(
                ejecucion,
                research=lambda _question: research_result(
                    "Heat changes the matrix.", "10.1000/verified"
                ),
            )

        assertion = ejecucion.aseveraciones.get()
        self.assertEqual(assertion.verificacion, "verified")
        self.assertEqual(assertion.certeza, Aseveracion.Certeza.PROBABLE)
        self.assertEqual(
            assertion.fuente_pasaje, "A resolved source-backed passage."
        )
        resolver.assert_called_once_with(
            doi="10.1000/verified",
            pmid=None,
            title="Authoritative mixing study",
        )

    def test_stored_claim_captures_operation_and_parameter_dependencies(self):
        from informes import models as informes_models
        from informes.pipeline import ejecutar_diagnostico
        from productos.models import Parametro

        parametro = Parametro.objects.create(
            nombre="Temperatura",
            unidad="°C",
            valor="80",
            operacion=self.operacion_a,
            empresa=self.empresa_a,
        )
        ejecucion = self.create_execution()
        result = ResearchResult(
            summary="Summary",
            claims=[ResearchClaim(text="A general scientific claim.")],
        )

        ejecutar_diagnostico(ejecucion, research=lambda _question: result)

        assertion = ejecucion.aseveraciones.get()
        dependencias = informes_models.DependenciaAseveracion.objects.filter(
            aseveracion=assertion
        )
        self.assertEqual(dependencias.count(), 2)
        self.assertEqual(
            dependencias.get(tipo="operacion").elemento_id,
            self.operacion_a.pk,
        )
        dependencia_parametro = dependencias.get(tipo="parametro")
        self.assertEqual(dependencia_parametro.elemento_id, parametro.pk)
        self.assertEqual(dependencia_parametro.valor_snapshot, "80")

    def test_blocked_or_escalated_question_records_pending_without_sending(self):
        from informes.pipeline import ejecutar_diagnostico

        for action in (EgressAction.BLOCK, EgressAction.ESCALATE_INTERNAL_REVIEW):
            with self.subTest(action=action):
                ejecucion = self.create_execution()
                research = mock.Mock()
                decision = EgressDecision(
                    action=action,
                    reason="Internal privacy review required.",
                )
                with mock.patch(
                    "informes.pipeline.EgressFilter.evaluate", return_value=decision
                ):
                    ejecutar_diagnostico(ejecucion, research=research)

                research.assert_not_called()
                assertion = ejecucion.aseveraciones.get()
                self.assertEqual(assertion.operacion, self.operacion_a)
                self.assertEqual(assertion.verificacion, "pending")
                self.assertEqual(assertion.certeza, Aseveracion.Certeza.HIPOTESIS)
                self.assertIn("Internal privacy review required", assertion.texto)
                ejecucion.refresh_from_db()
                self.assertEqual(
                    ejecucion.estado, EjecucionAnalisis.Estado.COMPLETADA
                )
                self.assertEqual(ejecucion.revisiones.get().estado, "en_cola")

    def test_research_exception_marks_execution_failed_with_cause(self):
        from informes.pipeline import ejecutar_diagnostico, solicitar_diagnostico

        ejecucion = solicitar_diagnostico(self.version_a)

        def failing_research(_question):
            raise RuntimeError("research service unavailable")

        with self.assertRaisesRegex(RuntimeError, "research service unavailable"):
            ejecutar_diagnostico(ejecucion, research=failing_research)

        ejecucion.refresh_from_db()
        self.assertEqual(ejecucion.estado, EjecucionAnalisis.Estado.FALLIDA)
        self.assertIn("RuntimeError", ejecucion.detalle_fallo)
        self.assertIn("research service unavailable", ejecucion.detalle_fallo)
        self.assertFalse(ejecucion.revisiones.exists())

    def test_failed_execution_resumes_from_the_first_pending_operation(self):
        from informes.pipeline import ejecutar_diagnostico, solicitar_diagnostico

        self.operacion_a.tipo = "Heating"
        self.operacion_a.descripcion = "first generic operation"
        self.operacion_a.orden = 1
        self.operacion_a.save()
        second = Operacion.objects.create(
            tipo="Cooling",
            descripcion="second generic operation",
            orden=2,
            version=self.version_a,
            empresa=self.empresa_a,
        )
        ejecucion = solicitar_diagnostico(self.version_a)
        calls = 0

        def fail_on_second_operation(_question):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("research service unavailable")
            return ResearchResult(
                summary="Summary",
                claims=[ResearchClaim(text="First operation claim.")],
            )

        with self.assertRaisesRegex(RuntimeError, "research service unavailable"):
            ejecutar_diagnostico(ejecucion, research=fail_on_second_operation)

        ejecucion.refresh_from_db()
        self.assertEqual(ejecucion.estado, EjecucionAnalisis.Estado.FALLIDA)
        self.assertIn("research service unavailable", ejecucion.detalle_fallo)
        first_assertion = ejecucion.aseveraciones.get(operacion=self.operacion_a)
        self.assertEqual(ejecucion.aseveraciones.count(), 1)
        self.assertFalse(ejecucion.revisiones.exists())

        resumed_research = mock.Mock(
            return_value=ResearchResult(
                summary="Summary",
                claims=[ResearchClaim(text="Second operation claim.")],
            )
        )
        revision = ejecutar_diagnostico(ejecucion, research=resumed_research)

        ejecucion.refresh_from_db()
        self.assertEqual(ejecucion.estado, EjecucionAnalisis.Estado.COMPLETADA)
        self.assertEqual(ejecucion.intentos, 2)
        resumed_research.assert_called_once()
        self.assertIn("second generic operation", resumed_research.call_args.args[0])
        self.assertEqual(
            ejecucion.aseveraciones.filter(operacion=self.operacion_a).count(), 1
        )
        self.assertEqual(
            ejecucion.aseveraciones.get(operacion=self.operacion_a).pk,
            first_assertion.pk,
        )
        self.assertEqual(ejecucion.aseveraciones.filter(operacion=second).count(), 1)
        self.assertEqual(ejecucion.aseveraciones.count(), 2)
        self.assertEqual(revision.estado, RevisionInforme.Estado.EN_COLA)
        self.assertEqual(
            ejecucion.revisiones.filter(estado=RevisionInforme.Estado.EN_COLA).count(),
            1,
        )

    def test_execution_records_new_resolution_and_estimated_runner_cost(self):
        from telemetria.models import IntentoCosto, ResolucionElemento
        from informes.pipeline import ejecutar_diagnostico

        ejecucion = self.create_execution()

        ejecutar_diagnostico(
            ejecucion,
            research=lambda _question: runner_research_result(
                "A newly researched claim.", input_tokens=1000, output_tokens=500
            ),
        )

        resolucion = ResolucionElemento.objects.get()
        self.assertEqual(resolucion.ejecucion, ejecucion)
        self.assertEqual(resolucion.tipo, "operacion")
        self.assertEqual(resolucion.elemento_id, self.operacion_a.pk)
        self.assertEqual(resolucion.resultado, "nuevo")
        costo = IntentoCosto.objects.get()
        self.assertEqual(costo.ejecucion, ejecucion)
        self.assertEqual(costo.intento, 1)
        self.assertEqual(costo.costo_api, Decimal("25.00"))
        self.assertEqual(costo.costo_compute, Decimal("0.00"))
        self.assertEqual(costo.moneda, "COP")
        self.assertEqual(costo.origen, "cliente")
        self.assertTrue(costo.estimado)

    def test_execution_records_acervo_without_research_and_injected_mixed(self):
        from telemetria.models import ResolucionElemento
        from informes.pipeline import ejecutar_diagnostico

        acervo = self.create_execution()
        self.create_assertion(acervo, operacion=self.operacion_a)
        research = mock.Mock()

        ejecutar_diagnostico(acervo, research=research)

        research.assert_not_called()
        self.assertEqual(acervo.resoluciones.get().resultado, "acervo")

        mixto = self.create_execution()
        ejecutar_diagnostico(
            mixto,
            research=lambda _question: ResearchResult(
                summary="Summary",
                claims=[ResearchClaim(text="Combined acervo and new research.")],
            ),
            resolution_classifier=lambda **_context: "mixto",
        )

        self.assertEqual(mixto.resoluciones.get().resultado, "mixto")
        self.assertEqual(ResolucionElemento.objects.count(), 2)

    def test_blocked_question_records_pending_resolution(self):
        from informes.pipeline import ejecutar_diagnostico

        ejecucion = self.create_execution()
        decision = EgressDecision(
            action=EgressAction.BLOCK,
            reason="Internal privacy review required.",
        )
        with mock.patch("informes.pipeline.EgressFilter.evaluate", return_value=decision):
            ejecutar_diagnostico(ejecucion, research=mock.Mock())

        self.assertEqual(ejecucion.resoluciones.get().resultado, "pendiente")

    def test_retry_adds_attempt_cost_without_duplicating_resolutions(self):
        from telemetria.models import IntentoCosto, ResolucionElemento
        from informes.pipeline import ejecutar_diagnostico

        self.operacion_a.orden = 1
        self.operacion_a.save(update_fields=["orden"])
        second = Operacion.objects.create(
            tipo="Cooling",
            descripcion="second generic operation",
            orden=2,
            version=self.version_a,
            empresa=self.empresa_a,
        )
        ejecucion = self.create_execution()
        calls = 0

        def fail_on_second_operation(_question):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("research service unavailable")
            return runner_research_result(
                "First operation claim.", input_tokens=100, output_tokens=50
            )

        with self.assertRaisesRegex(RuntimeError, "research service unavailable"):
            ejecutar_diagnostico(ejecucion, research=fail_on_second_operation)
        ejecutar_diagnostico(
            ejecucion,
            research=lambda _question: runner_research_result(
                "Second operation claim.", input_tokens=200, output_tokens=100
            ),
        )

        self.assertEqual(
            ResolucionElemento.objects.filter(ejecucion=ejecucion).count(), 2
        )
        self.assertEqual(
            ejecucion.resoluciones.get(elemento_id=self.operacion_a.pk).resultado,
            "nuevo",
        )
        self.assertEqual(
            ejecucion.resoluciones.get(elemento_id=second.pk).resultado,
            "nuevo",
        )
        costos = list(IntentoCosto.objects.filter(ejecucion=ejecucion).order_by("intento"))
        self.assertEqual([costo.intento for costo in costos], [1, 2])
        self.assertEqual(
            [costo.costo_api for costo in costos],
            [Decimal("2.50"), Decimal("5.00")],
        )
        self.assertTrue(all(costo.estimado for costo in costos))

    def test_company_b_cannot_trigger_or_read_company_a_execution(self):
        from informes.pipeline import solicitar_diagnostico

        ejecucion = solicitar_diagnostico(self.version_a)
        with self.assertRaises(EjecucionAnalisis.DoesNotExist):
            EjecucionAnalisis.objects.for_user(self.user_b).get(pk=ejecucion.pk)

        with mock.patch("informes.pipeline.run_research") as live_research:
            with self.assertRaises(CommandError) as context:
                call_command(
                    "diagnosticar",
                    self.producto_a.pk,
                    empresa=self.empresa_b.pk,
                )
        self.assertIn(str(self.producto_a.pk), str(context.exception))
        live_research.assert_not_called()
        self.assertEqual(EjecucionAnalisis.objects.count(), 1)


class DiagnoseCommandTests(InformesFixtureTestCase):
    def test_command_runs_end_to_end_and_prints_summary(self):
        self.operacion_a.descripcion = "a generic mixing operation"
        self.operacion_a.save()
        result = ResearchResult(
            summary="Summary",
            claims=[ResearchClaim(text="A general scientific claim.")],
        )
        output = StringIO()

        with mock.patch("informes.pipeline.run_research", return_value=result) as research:
            call_command(
                "diagnosticar",
                self.producto_a.pk,
                empresa=self.empresa_a.pk,
                stdout=output,
            )

        research.assert_called_once()
        ejecucion = EjecucionAnalisis.objects.get()
        revision = ejecucion.revisiones.get()
        summary = output.getvalue()
        self.assertIn(f"Execution {ejecucion.pk}", summary)
        self.assertIn("completada", summary)
        self.assertIn("Assertions: 1", summary)
        self.assertIn(f"Revision: {revision.pk}", summary)
        self.version_a.refresh_from_db()
        self.assertEqual(self.version_a.estado, Version.Estado.CONGELADA)

    def test_command_uses_latest_version_when_no_draft_exists(self):
        self.version_a.estado = Version.Estado.CONGELADA
        self.version_a.save(update_fields=["estado"])
        result = ResearchResult(summary="Summary", claims=[])

        with mock.patch("informes.pipeline.run_research", return_value=result):
            call_command(
                "diagnosticar", self.producto_a.pk, empresa=self.empresa_a.pk
            )

        self.assertEqual(EjecucionAnalisis.objects.get().version, self.version_a)

    def test_missing_product_has_clear_error_and_creates_nothing(self):
        with self.assertRaises(CommandError) as context:
            call_command(
                "diagnosticar", 999999, empresa=self.empresa_a.pk
            )

        self.assertIn("999999", str(context.exception))
        self.assertFalse(EjecucionAnalisis.objects.exists())
