"""Django-independent scientific literature search tools."""

from .config import Settings, get_settings
from .crossref import CrossrefClient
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
from .pubmed import PubMedClient
from .research import (
    CandidateCitation,
    ResearchClaim,
    ResearchClients,
    ResearchResult,
    run_research,
)
from .verifier import CitationClaim, CitationVerification, CitationVerifier, FieldDifference

__all__ = [
    "AcademicResult",
    "AcademicSearchError",
    "CitationClaim",
    "CitationVerification",
    "CitationVerifier",
    "CandidateCitation",
    "CrossrefClient",
    "EgressAction",
    "EgressDecision",
    "EgressFilter",
    "EuropePMCClient",
    "FieldDifference",
    "OutboundPayload",
    "PrivateContext",
    "RecipeItem",
    "ResearchClaim",
    "ResearchClients",
    "ResearchResult",
    "OpenAlexClient",
    "PubMedClient",
    "Settings",
    "get_settings",
    "run_research",
]
