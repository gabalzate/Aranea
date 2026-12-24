import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from investigacion.models import AcademicResult
from investigacion.research import ResearchClients
from investigacion.runner import ResearchRunner
from investigacion.verifier import CitationClaim, CitationVerification


PLAN_ARGS = {"sub_questions": ["Kefir fermentation", "Kefir microbes"]}
RESEARCH_ARGS = {
    "summary": "Kefir is fermented milk.",
    "claims": [
        {
            "text": "Kefir contains a mixed microbial community.",
            "citations": [{"title": "Kefir study", "doi": "10.1000/kefir"}],
        }
    ],
}


class FakeSearchClient:
    def __init__(self, source: str) -> None:
        self.source = source
        self.calls: list[tuple[str, int]] = []
        self.fail = False

    def search(self, query: str, limit: int = 5) -> list[AcademicResult]:
        self.calls.append((query, limit))
        if self.fail:
            raise RuntimeError("forced search failure")
        return [
            AcademicResult(
                title=f"{self.source} kefir study",
                doi="10.1000/kefir",
                source=self.source,
                source_url=f"https://example.org/{self.source}",
                retrieval_date=date(2026, 1, 1),
            )
        ]


class FakeVerifier:
    def __init__(self) -> None:
        self.calls: list[CitationClaim] = []

    def verify(self, claim: CitationClaim) -> CitationVerification:
        self.calls.append(claim)
        return CitationVerification(
            status="verified",
            claim=claim,
            detail="Verified by the deterministic test double.",
        )


def fake_clients() -> ResearchClients:
    return ResearchClients(
        openalex=FakeSearchClient("OpenAlex"),
        crossref=FakeSearchClient("Crossref"),
        europe_pmc=FakeSearchClient("Europe PMC"),
        pubmed=FakeSearchClient("PubMed"),
    )


class ResearchRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        environment = patch.dict(
            os.environ,
            {
                "PYDANTIC_AI_NO_BANNER": "1",
                "PYDANTIC_AI_NO_VERSION_CHECK": "1",
            },
        )
        environment.start()
        self.addCleanup(environment.stop)
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.checkpoint_dir = Path(temporary_directory.name)
        self.model_calls: list[str] = []

        def respond(messages, info):
            self.model_calls.append("plan" if not self.model_calls else "sintesis")
            arguments = PLAN_ARGS if len(self.model_calls) == 1 else RESEARCH_ARGS
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        info.output_tools[0].name,
                        arguments,
                        tool_call_id=f"call-{len(self.model_calls)}",
                    )
                ]
            )

        self.model = FunctionModel(respond)
        self.clients = fake_clients()
        self.verifier = FakeVerifier()

    def make_runner(self) -> ResearchRunner:
        return ResearchRunner(
            model=self.model,
            clients=self.clients,
            verifier=self.verifier,
            prompt_version="test-v1",
        )

    def checkpoint(self, step: str) -> dict:
        path = self.checkpoint_dir / "task-1" / f"{step}.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def test_full_run_writes_one_complete_checkpoint_per_step(self) -> None:
        result = self.make_runner().run(
            "task-1", "How does kefir fermentation work?", self.checkpoint_dir
        )

        self.assertEqual(result.plan.sub_questions, PLAN_ARGS["sub_questions"])
        self.assertEqual(len(result.searches), 8)
        self.assertEqual(result.synthesis.summary, RESEARCH_ARGS["summary"])
        self.assertEqual(len(result.verifications), 1)
        self.assertEqual(
            result.verifications[0].verifications[0].status, "verified"
        )
        self.assertEqual(self.model_calls, ["plan", "sintesis"])
        for step in ("plan", "busqueda", "sintesis", "verificacion"):
            checkpoint = self.checkpoint(step)
            self.assertEqual(checkpoint["step"], step)
            self.assertEqual(checkpoint["status"], "completed")
            self.assertEqual(checkpoint["prompt_version"], "test-v1")
            self.assertTrue(checkpoint["model_id"])
            self.assertIsNotNone(checkpoint["started_at"])
            self.assertIsNotNone(checkpoint["ended_at"])
            self.assertGreaterEqual(checkpoint["duration_seconds"], 0)
            self.assertIn("inputs", checkpoint)
            self.assertIn("outputs", checkpoint)
        self.assertEqual(
            self.checkpoint("plan")["outputs"]["sub_questions"],
            PLAN_ARGS["sub_questions"],
        )
        self.assertEqual(len(self.checkpoint("verificacion")["outputs"]["claims"]), 1)

    def test_failure_is_saved_and_resume_does_not_repeat_completed_steps(self) -> None:
        self.clients.crossref.fail = True
        runner = self.make_runner()

        with self.assertRaisesRegex(RuntimeError, "forced search failure"):
            runner.run("task-1", "How does kefir fermentation work?", self.checkpoint_dir)

        self.assertEqual(self.checkpoint("plan")["status"], "completed")
        failed = self.checkpoint("busqueda")
        self.assertEqual(failed["status"], "failed")
        self.assertIn("forced search failure", failed["error"])
        self.assertFalse((self.checkpoint_dir / "task-1" / "sintesis.json").exists())
        original_plan_start = self.checkpoint("plan")["started_at"]

        self.clients.crossref.fail = False
        result = runner.run(
            "task-1", "How does kefir fermentation work?", self.checkpoint_dir
        )

        self.assertEqual(self.model_calls, ["plan", "sintesis"])
        self.assertEqual(self.checkpoint("plan")["started_at"], original_plan_start)
        self.assertEqual(self.checkpoint("busqueda")["status"], "completed")
        self.assertEqual(result.synthesis.summary, RESEARCH_ARGS["summary"])

    def test_changed_search_input_invalidates_only_dependent_steps(self) -> None:
        runner = self.make_runner()
        runner.run(
            "task-1",
            "How does kefir fermentation work?",
            self.checkpoint_dir,
            search_limit=1,
        )
        original_plan_start = self.checkpoint("plan")["started_at"]

        runner.run(
            "task-1",
            "How does kefir fermentation work?",
            self.checkpoint_dir,
            search_limit=2,
        )

        self.assertEqual(self.model_calls, ["plan", "sintesis", "sintesis"])
        self.assertEqual(self.checkpoint("plan")["started_at"], original_plan_start)
        self.assertEqual(self.checkpoint("busqueda")["inputs"]["search_limit"], 2)
        self.assertEqual(self.checkpoint("sintesis")["status"], "completed")
        self.assertEqual(self.checkpoint("verificacion")["status"], "completed")
        for client in (
            self.clients.openalex,
            self.clients.crossref,
            self.clients.europe_pmc,
            self.clients.pubmed,
        ):
            self.assertEqual([limit for _, limit in client.calls], [1, 1, 2, 2])
        self.assertEqual(len(self.verifier.calls), 2)


if __name__ == "__main__":
    unittest.main()
