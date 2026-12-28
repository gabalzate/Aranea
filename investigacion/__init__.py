"""Django-independent scientific literature search tools."""

from .config import Settings, get_settings
from .crossref import CrossrefClient
from .embeddings import EmbeddingsClient
from .egress import (
    EgressAction,
    EgressDecision,
    EgressFilter,
    OutboundPayload,
    PrivateContext,
    RecipeItem,
)
from .europe_pmc import EuropePMCClient
from .http import AcademicSearchError
from .models import AcademicResult
from .openalex import OpenAlexClient
from .passage import resolver_pasaje
from .pubmed import PubMedClient
from .research import (
    CandidateCitation,
    ResearchClaim,
    ResearchClients,
    ResearchResult,
    run_research,
)
from .runner import (
    ClaimVerifications,
    ResearchPlan,
    ResearchRunResult,
    ResearchRunner,
    SearchRecord,
    StepCheckpoint,
)
from .verifier import CitationClaim, CitationVerification, CitationVerifier, FieldDifference

__all__ = [
    "AcademicResult",
    "AcademicSearchError",
    "CitationClaim",
    "CitationVerification",
    "CitationVerifier",
    "CandidateCitation",
    "ClaimVerifications",
    "CrossrefClient",
    "EgressAction",
    "EgressDecision",
    "EgressFilter",
    "EmbeddingsClient",
    "EuropePMCClient",
    "FieldDifference",
    "OutboundPayload",
    "PrivateContext",
    "RecipeItem",
    "ResearchClaim",
    "ResearchClients",
    "ResearchPlan",
    "ResearchResult",
    "ResearchRunResult",
    "ResearchRunner",
    "SearchRecord",
    "StepCheckpoint",
    "OpenAlexClient",
    "PubMedClient",
    "Settings",
    "get_settings",
    "resolver_pasaje",
    "run_research",
]
