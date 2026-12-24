"""Pydantic AI research agent using NaN and open academic indices."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel, Field, model_validator
from pydantic_ai import Agent, RunContext
from pydantic_ai.models import Model
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai_compatible import OpenAICompatibleProvider

from .config import Settings, get_settings
from .crossref import CrossrefClient
from .europe_pmc import EuropePMCClient
from .models import AcademicResult
from .openalex import OpenAlexClient
from .pubmed import PubMedClient


class CandidateCitation(BaseModel):
    """An unverified citation candidate supplied by the model."""

    title: str = Field(min_length=1)
    doi: str | None = None
    pmid: str | None = None

    @model_validator(mode="after")
    def require_identifier(self) -> CandidateCitation:
        if not (self.doi and self.doi.strip()) and not (self.pmid and self.pmid.strip()):
            raise ValueError("a candidate citation requires a DOI or PMID")
        return self


class ResearchClaim(BaseModel):
    """One answer claim and its candidate, not yet verified, citations."""

    text: str = Field(min_length=1)
    citations: list[CandidateCitation] = Field(default_factory=list)


class ResearchResult(BaseModel):
    """Structured research answer returned by the agent."""

    summary: str = Field(min_length=1)
    claims: list[ResearchClaim] = Field(default_factory=list)


class SearchClient(Protocol):
    def search(self, query: str, limit: int = 5) -> list[AcademicResult]: ...


@dataclass
class ResearchClients:
    """Academic clients supplied to the agent as run dependencies."""

    openalex: SearchClient
    crossref: SearchClient
    europe_pmc: SearchClient
    pubmed: SearchClient


def build_nan_model(settings: Settings) -> OpenAIChatModel:
    """Build the configured NaN model without making a network request."""

    if not settings.has_nan_api_key:
        raise ValueError("NAN_API_KEY is required for live research")
    provider = OpenAICompatibleProvider(
        "nan",
        base_url=settings.nan_base_url,
        api_key=settings.nan_api_key,
    )
    return OpenAIChatModel(settings.nan_model, provider=provider)


def build_research_agent(
    *,
    settings: Settings | None = None,
    model: Model | None = None,
) -> Agent[ResearchClients, ResearchResult]:
    """Build an agent; a test model can replace the configured live model."""

    settings = settings or get_settings()
    agent = Agent[ResearchClients, ResearchResult](
        model=model if model is not None else build_nan_model(settings),
        deps_type=ResearchClients,
        output_type=ResearchResult,
        instructions=(
            "Answer the de-identified scientific question using the academic "
            "search tools when evidence is needed. Return a short summary and "
            "distinct claims. Attach only source-backed candidate citations with "
            "their claimed title and DOI or PMID; never invent identifiers. "
            "Candidates remain unverified until the deterministic verifier runs."
        ),
    )

    @agent.tool
    def search_openalex(
        ctx: RunContext[ResearchClients], query: str, limit: int = 5
    ) -> list[AcademicResult]:
        """Search OpenAlex for academic works matching a scientific query."""

        return ctx.deps.openalex.search(query, limit)

    @agent.tool
    def search_crossref(
        ctx: RunContext[ResearchClients], query: str, limit: int = 5
    ) -> list[AcademicResult]:
        """Search Crossref for academic works matching a scientific query."""

        return ctx.deps.crossref.search(query, limit)

    @agent.tool
    def search_europe_pmc(
        ctx: RunContext[ResearchClients], query: str, limit: int = 5
    ) -> list[AcademicResult]:
        """Search Europe PMC for biomedical literature matching a query."""

        return ctx.deps.europe_pmc.search(query, limit)

    @agent.tool
    def search_pubmed(
        ctx: RunContext[ResearchClients], query: str, limit: int = 5
    ) -> list[AcademicResult]:
        """Search PubMed for biomedical literature matching a query."""

        return ctx.deps.pubmed.search(query, limit)

    return agent


def run_research(
    question: str,
    *,
    settings: Settings | None = None,
    model: Model | None = None,
    clients: ResearchClients | None = None,
) -> ResearchResult:
    """Run an already de-identified question; callers apply the egress filter."""

    settings = settings or get_settings()
    clients = clients or ResearchClients(
        openalex=OpenAlexClient(mailto=settings.openalex_mailto),
        crossref=CrossrefClient(),
        europe_pmc=EuropePMCClient(),
        pubmed=PubMedClient(),
    )
    agent = build_research_agent(settings=settings, model=model)
    return agent.run_sync(question, deps=clients).output
