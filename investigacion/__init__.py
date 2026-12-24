"""Django-independent scientific literature search tools."""

from .config import Settings, get_settings
from .crossref import CrossrefClient
from .europe_pmc import EuropePMCClient
from .http import AcademicSearchError
from .models import AcademicResult
from .openalex import OpenAlexClient
from .pubmed import PubMedClient

__all__ = [
    "AcademicResult",
    "AcademicSearchError",
    "CrossrefClient",
    "EuropePMCClient",
    "OpenAlexClient",
    "PubMedClient",
    "Settings",
    "get_settings",
]
