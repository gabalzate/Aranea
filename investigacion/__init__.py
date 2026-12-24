"""Django-independent scientific literature search tools."""

from .config import Settings, get_settings
from .crossref import CrossrefClient
from .europe_pmc import EuropePMCClient
from .http import AcademicSearchError
from .models import AcademicResult
from .openalex import OpenAlexClient
from .pubmed import PubMedClient
from .verifier import CitationClaim, CitationVerification, CitationVerifier, FieldDifference

__all__ = [
    "AcademicResult",
    "AcademicSearchError",
    "CitationClaim",
    "CitationVerification",
    "CitationVerifier",
    "CrossrefClient",
    "EuropePMCClient",
    "FieldDifference",
    "OpenAlexClient",
    "PubMedClient",
    "Settings",
    "get_settings",
]
