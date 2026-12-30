"""Behavior tests for PostgreSQL-backed research task orchestration."""

from importlib import import_module
from unittest import mock

from django.urls import reverse
from procrastinate.contrib.django import app
from procrastinate.testing import InMemoryConnector

from informes.models import EjecucionAnalisis, RevisionInforme
from informes.pipeline import solicitar_diagnostico
from informes.tests import InformesFixtureTestCase


class InMemoryQueueTestCase(InformesFixtureTestCase):
    """Isolate queue assertions from the PostgreSQL test database."""

    def setUp(self):
        super().setUp()
        self.connector = InMemoryConnector()
        self.connector_context = app.replace_connector(self.connector)
        self.connector_context.__enter__()

    def tearDown(self):
        self.connector_context.__exit__(None, None, None)
        super().tearDown()


class DiagnosisRequestQueueTests(InMemoryQueueTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.user_a)
        self.url = reverse("solicitar_diagnostico", args=[self.version_a.pk])

    def test_pilot_request_only_defers_pending(self):
        pair = (self.version_a.empresa_id, self.version_a.pk)
        with self.settings(PILOTO_DIAGNOSTICOS=(pair,)), mock.patch(
            "informes.pipeline.modelo_actual", return_value="fijo"
        ):
            self.client.post(self.url)
        run = EjecucionAnalisis.objects.get()
        self.assertEqual([job["args"] for job in self.connector.jobs.values()],
                         [{"ejecucion_id": run.pk, "solo_pendiente": True}])

    def test_pilot_blank_model_rejects_request_without_fallback(self):
        pair = (self.version_a.empresa_id, self.version_a.pk)
        estado = self.version_a.estado
        with self.settings(PILOTO_DIAGNOSTICOS=(pair,)), mock.patch(
            "informes.pipeline.modelo_actual", return_value=" "
        ):
            response = self.client.post(self.url)
        self.assertRedirects(response, reverse("version_detail", args=[self.version_a.producto_id]),
                             fetch_redirect_response=False)
        self.version_a.refresh_from_db()
        self.assertEqual(self.version_a.estado, estado)
        self.assertFalse(EjecucionAnalisis.objects.exists())
        self.assertFalse(self.connector.jobs)

    def test_request_defers_research_and_returns_a_pending_execution(self):
        with mock.patch("informes.pipeline.run_research") as research:
            response = self.client.post(self.url)

        ejecucion = EjecucionAnalisis.objects.get()
        self.assertRedirects(
            response, reverse("ejecucion_detail", args=[ejecucion.pk])
        )
        self.assertEqual(ejecucion.estado, EjecucionAnalisis.Estado.PENDIENTE)
        self.assertFalse(RevisionInforme.objects.exists())
        research.assert_not_called()
        self.assertEqual(len(self.connector.jobs), 1)
        job = next(iter(self.connector.jobs.values()))
        self.assertEqual(job["task_name"], "informes.tasks.ejecutar_diagnostico_task")
        self.assertEqual(job["args"], {"ejecucion_id": ejecucion.pk})
        self.assertEqual(job["queue_name"], "research")
        self.assertEqual(job["status"], "todo")
        self.assertEqual(job["lock"], f"diagnosis:{ejecucion.pk}")
        self.assertEqual(job["queueing_lock"], f"diagnosis:{ejecucion.pk}")

    def test_duplicate_request_does_not_enqueue_another_job(self):
        first = self.client.post(self.url)
        ejecucion = EjecucionAnalisis.objects.get()
        second = self.client.post(self.url)

        self.assertRedirects(
            first, reverse("ejecucion_detail", args=[ejecucion.pk])
        )
        self.assertRedirects(
            second, reverse("ejecucion_detail", args=[ejecucion.pk])
        )
        self.assertEqual(EjecucionAnalisis.objects.count(), 1)
        self.assertEqual(len(self.connector.jobs), 1)

    def test_direct_pipeline_request_does_not_enqueue_management_command_work(self):
        ejecucion = solicitar_diagnostico(self.version_a)

        self.assertEqual(ejecucion.estado, EjecucionAnalisis.Estado.PENDIENTE)
        self.assertEqual(self.connector.jobs, {})


class ResearchTaskTests(InMemoryQueueTestCase):
    @property
    def tasks(self):
        return import_module("informes.tasks")

    def test_diagnosis_task_calls_pipeline_and_is_idempotent_after_completion(self):
        ejecucion = self.create_execution()

        def complete(execution):
            execution.transition_to(EjecucionAnalisis.Estado.EJECUTANDO)
            execution.transition_to(EjecucionAnalisis.Estado.COMPLETADA)
            return RevisionInforme.objects.create(
                empresa=execution.empresa, ejecucion=execution
            )

        with mock.patch.object(
            self.tasks, "ejecutar_diagnostico", side_effect=complete
        ) as pipeline:
            revision = self.tasks.ejecutar_diagnostico_task(ejecucion.pk)
            repeated = self.tasks.ejecutar_diagnostico_task(ejecucion.pk)

        self.assertIsInstance(revision, RevisionInforme)
        self.assertIsNone(repeated)
        pipeline.assert_called_once()
        called_execution = pipeline.call_args.args[0]
        self.assertEqual(called_execution.pk, ejecucion.pk)
        ejecucion.refresh_from_db()
        self.assertEqual(ejecucion.estado, EjecucionAnalisis.Estado.COMPLETADA)

    def test_diagnosis_task_failure_is_contained_and_execution_is_fallida(self):
        ejecucion = self.create_execution()

        def fail(execution):
            execution.transition_to(EjecucionAnalisis.Estado.EJECUTANDO)
            execution.transition_to(EjecucionAnalisis.Estado.FALLIDA)
            execution.detalle_fallo = "operation 1: RuntimeError: unavailable"
            execution.save(update_fields=["detalle_fallo"])
            raise RuntimeError("unavailable")

        with mock.patch.object(
            self.tasks, "ejecutar_diagnostico", side_effect=fail
        ):
            with self.assertLogs("informes.tasks", level="ERROR"):
                result = self.tasks.ejecutar_diagnostico_task(ejecucion.pk)

        self.assertIsNone(result)
        ejecucion.refresh_from_db()
        self.assertEqual(ejecucion.estado, EjecucionAnalisis.Estado.FALLIDA)
        self.assertIn("unavailable", ejecucion.detalle_fallo)

    def test_other_research_tasks_call_pipelines_without_duplicate_executions(self):
        cases = (
            ("calcular_composicion_task", "calcular_composicion", "composicion"),
            ("generar_mejoras_task", "generar_mejoras", "mejoras"),
            ("generar_atributos_task", "generar_atributos", "atributos"),
        )
        for task_name, pipeline_name, execution_type in cases:
            with self.subTest(task=task_name):
                def complete(version, *, modelo=None, _execution_type=execution_type):
                    execution = EjecucionAnalisis.objects.create(
                        empresa=version.empresa,
                        version=version,
                        tipo=_execution_type,
                        estado=EjecucionAnalisis.Estado.COMPLETADA,
                    )
                    return RevisionInforme.objects.create(
                        empresa=version.empresa, ejecucion=execution
                    )

                with mock.patch.object(
                    self.tasks, pipeline_name, side_effect=complete
                ) as pipeline:
                    task = getattr(self.tasks, task_name)
                    revision = task(self.version_a.pk)
                    repeated = task(self.version_a.pk)

                self.assertIsInstance(revision, RevisionInforme)
                self.assertIsNone(repeated)
                pipeline.assert_called_once()
                self.assertEqual(pipeline.call_args.args[0].pk, self.version_a.pk)
