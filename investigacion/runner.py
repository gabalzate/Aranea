"""Saved, resumable orchestration of the four research steps."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field
from pydantic_ai import Agent
from pydantic_ai.models import Model

from .config import Settings, get_settings
from .crossref import CrossrefClient
from .europe_pmc import EuropePMCClient
from .models import AcademicResult
from .openalex import OpenAlexClient
from .pubmed import PubMedClient
from .research import (
    ResearchClients,
    ResearchResult,
    build_nan_model,
    build_research_agent,
)
from .verifier import CitationClaim, CitationVerification, CitationVerifier


StepName = Literal["plan", "busqueda", "sintesis", "verificacion"]
STEP_ORDER: tuple[StepName, ...] = ("plan", "busqueda", "sintesis", "verificacion")


class ResearchPlan(BaseModel):
    """The ordered scientific sub-questions investigated by one run."""

    sub_questions: list[str] = Field(min_length=1)


class StepCheckpoint(BaseModel):
    """Durable metadata and serialized values for one step attempt."""

    task_id: str
    step: StepName
    status: Literal["pending", "running", "completed", "failed"]
    inputs: dict[str, Any] = Field(default_factory=dict)
    outputs: dict[str, Any] = Field(default_factory=dict)
    model_id: str | None = None
    prompt_version: str
    started_at: datetime | None = None
    ended_at: datetime | None = None
    duration_seconds: float | None = None
    token_usage: dict[str, int] | None = None
    cost: float | None = None
    error: str | None = None


class SearchRecord(BaseModel):
    """All results returned by one client for one planned sub-question."""

    query: str
    client: str
    results: list[AcademicResult] = Field(default_factory=list)


class ClaimVerifications(BaseModel):
    """Every deterministic citation verdict attached to one synthesis claim."""

    claim_text: str
    verifications: list[CitationVerification] = Field(default_factory=list)


class ResearchRunResult(BaseModel):
    """The reconstructed outputs and checkpoints of a complete research run."""

    task_id: str
    plan: ResearchPlan
    searches: list[SearchRecord]
    synthesis: ResearchResult
    verifications: list[ClaimVerifications]
    checkpoints: list[StepCheckpoint]


@dataclass
class _StepOutcome:
    outputs: dict[str, Any]
    token_usage: dict[str, int] | None = None
    cost: float | None = None


class ResearchRunner:
    """Run or resume plan -> search -> synthesis -> verification checkpoints."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        model: Model | None = None,
        clients: ResearchClients | None = None,
        verifier: CitationVerifier | None = None,
        prompt_version: str = "research-v1",
    ) -> None:
        self.settings = settings or get_settings()
        self.model = model if model is not None else build_nan_model(self.settings)
        self.clients = clients or ResearchClients(
            openalex=OpenAlexClient(mailto=self.settings.openalex_mailto),
            crossref=CrossrefClient(),
            europe_pmc=EuropePMCClient(),
            pubmed=PubMedClient(),
        )
        self.verifier = verifier or CitationVerifier()
        self.prompt_version = prompt_version
        model_name = getattr(self.model, "model_name", None)
        self.model_id = str(model_name or self.settings.nan_model)

    def run(
        self,
        task_id: str,
        question: str,
        checkpoint_dir: str | Path,
        *,
        search_limit: int = 5,
    ) -> ResearchRunResult:
        """Skip valid completed steps and rerun failed or invalidated ones."""

        if not re.fullmatch(r"[A-Za-z0-9_-]+", task_id):
            raise ValueError("task_id may contain only letters, numbers, '_' and '-'")
        if not question.strip():
            raise ValueError("question must not be empty")
        if not 1 <= search_limit <= 100:
            raise ValueError("search_limit must be between 1 and 100")

        directory = Path(checkpoint_dir) / task_id
        directory.mkdir(parents=True, exist_ok=True)

        plan_inputs = {"task_id": task_id, "question": question}
        plan_checkpoint = self._execute_step(
            directory,
            "plan",
            plan_inputs,
            lambda: self._plan(question),
        )
        plan = ResearchPlan.model_validate(plan_checkpoint.outputs)

        search_inputs = {
            "task_id": task_id,
            "plan": plan.model_dump(mode="json"),
            "search_limit": search_limit,
        }
        search_checkpoint = self._execute_step(
            directory,
            "busqueda",
            search_inputs,
            lambda: self._search(plan, search_limit),
        )
        searches = [
            SearchRecord.model_validate(record)
            for record in search_checkpoint.outputs["records"]
        ]

        synthesis_inputs = {
            "task_id": task_id,
            "question": question,
            "plan": plan.model_dump(mode="json"),
            "searches": search_checkpoint.outputs["records"],
        }
        synthesis_checkpoint = self._execute_step(
            directory,
            "sintesis",
            synthesis_inputs,
            lambda: self._synthesize(question, plan, searches),
        )
        synthesis = ResearchResult.model_validate(synthesis_checkpoint.outputs)

        verification_inputs = {
            "task_id": task_id,
            "synthesis": synthesis.model_dump(mode="json"),
        }
        verification_checkpoint = self._execute_step(
            directory,
            "verificacion",
            verification_inputs,
            lambda: self._verify(synthesis),
        )
        verifications = [
            ClaimVerifications.model_validate(claim)
            for claim in verification_checkpoint.outputs["claims"]
        ]

        return ResearchRunResult(
            task_id=task_id,
            plan=plan,
            searches=searches,
            synthesis=synthesis,
            verifications=verifications,
            checkpoints=[
                plan_checkpoint,
                search_checkpoint,
                synthesis_checkpoint,
                verification_checkpoint,
            ],
        )

    def _plan(self, question: str) -> _StepOutcome:
        agent = Agent[None, ResearchPlan](
            model=self.model,
            output_type=ResearchPlan,
            instructions=(
                "Break the de-identified scientific question into a small ordered "
                "list of distinct sub-questions suitable for academic literature "
                "search. Do not answer them and do not invent citations."
            ),
        )
        run = agent.run_sync(question)
        return _StepOutcome(
            outputs=run.output.model_dump(mode="json"),
            token_usage=self._token_usage(run),
        )

    def _search(self, plan: ResearchPlan, search_limit: int) -> _StepOutcome:
        records = self.search_records(plan, self.clients, search_limit)
        return _StepOutcome(
            outputs={"records": [record.model_dump(mode="json") for record in records]}
        )

    @staticmethod
    def search_records(
        plan: ResearchPlan, providers: ResearchClients, search_limit: int
    ) -> list[SearchRecord]:
        """Synchronous search stage, independent of filesystem checkpoints."""
        clients = (
            ("OpenAlex", providers.openalex),
            ("Crossref", providers.crossref),
            ("Europe PMC", providers.europe_pmc),
            ("PubMed", providers.pubmed),
        )
        return [
            SearchRecord(
                query=sub_question,
                client=client_name,
                results=client.search(sub_question, search_limit),
            )
            for sub_question in plan.sub_questions
            for client_name, client in clients
        ]

    def _synthesize(
        self,
        question: str,
        plan: ResearchPlan,
        searches: list[SearchRecord],
    ) -> _StepOutcome:
        search_context = json.dumps(
            [record.model_dump(mode="json") for record in searches],
            ensure_ascii=False,
        )
        prompt = (
            f"Scientific question:\n{question}\n\n"
            f"Planned sub-questions:\n"
            f"{json.dumps(plan.sub_questions, ensure_ascii=False)}\n\n"
            "Authoritative academic metadata already retrieved; use relevant "
            f"records and their real identifiers:\n{search_context}"
        )
        agent = build_research_agent(settings=self.settings, model=self.model)
        run = agent.run_sync(prompt, deps=self.clients)
        return _StepOutcome(
            outputs=run.output.model_dump(mode="json"),
            token_usage=self._token_usage(run),
        )

    def _verify(self, synthesis: ResearchResult) -> _StepOutcome:
        claims = [
            ClaimVerifications(
                claim_text=claim.text,
                verifications=[
                    self.verifier.verify(
                        CitationClaim(
                            title=citation.title,
                            doi=citation.doi,
                            pmid=citation.pmid,
                        )
                    )
                    for citation in claim.citations
                ],
            )
            for claim in synthesis.claims
        ]
        return _StepOutcome(
            outputs={"claims": [claim.model_dump(mode="json") for claim in claims]}
        )

    @staticmethod
    def _token_usage(run: Any) -> dict[str, int]:
        usage = run.usage
        values = {
            name: getattr(usage, name, None)
            for name in ("input_tokens", "output_tokens", "total_tokens")
        }
        return {
            name: value for name, value in values.items() if isinstance(value, int)
        }

    def _execute_step(
        self,
        directory: Path,
        step: StepName,
        inputs: dict[str, Any],
        function: Callable[[], _StepOutcome],
    ) -> StepCheckpoint:
        path = directory / f"{step}.json"
        previous = self._read_checkpoint(path)
        if (
            previous is not None
            and previous.status == "completed"
            and previous.inputs == inputs
            and previous.prompt_version == self.prompt_version
        ):
            return previous

        self._invalidate_dependents(directory, step)
        started_at = datetime.now(UTC)
        started_clock = time.monotonic()
        running = StepCheckpoint(
            task_id=inputs["task_id"],
            step=step,
            status="running",
            inputs=inputs,
            model_id=self.model_id,
            prompt_version=self.prompt_version,
            started_at=started_at,
        )
        self._write_checkpoint(path, running)
        try:
            outcome = function()
        except Exception as exc:
            failed = running.model_copy(
                update={
                    "status": "failed",
                    "ended_at": datetime.now(UTC),
                    "duration_seconds": time.monotonic() - started_clock,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            self._write_checkpoint(path, failed)
            raise

        completed = running.model_copy(
            update={
                "status": "completed",
                "outputs": outcome.outputs,
                "ended_at": datetime.now(UTC),
                "duration_seconds": time.monotonic() - started_clock,
                "token_usage": outcome.token_usage,
                "cost": outcome.cost,
            }
        )
        self._write_checkpoint(path, completed)
        return completed

    def _invalidate_dependents(self, directory: Path, step: StepName) -> None:
        for dependent in STEP_ORDER[STEP_ORDER.index(step) + 1 :]:
            path = directory / f"{dependent}.json"
            checkpoint = self._read_checkpoint(path)
            if checkpoint is not None and checkpoint.status != "pending":
                pending = checkpoint.model_copy(
                    update={
                        "status": "pending",
                        "outputs": {},
                        "started_at": None,
                        "ended_at": None,
                        "duration_seconds": None,
                        "token_usage": None,
                        "cost": None,
                        "error": "Invalidated by an upstream step change.",
                    }
                )
                self._write_checkpoint(path, pending)

    @staticmethod
    def _read_checkpoint(path: Path) -> StepCheckpoint | None:
        try:
            raw = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        return StepCheckpoint.model_validate_json(raw)

    @staticmethod
    def _write_checkpoint(path: Path, checkpoint: StepCheckpoint) -> None:
        path.write_text(checkpoint.model_dump_json(indent=2), encoding="utf-8")
