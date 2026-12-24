"""OpenAlex academic literature search."""

from __future__ import annotations

from typing import Any

from .config import get_settings
from .http import BaseAcademicClient
from .models import AcademicResult, utc_today


OPENALEX_WORKS_URL = "https://api.openalex.org/works"


def _abstract_from_inverted_index(index: dict[str, list[int]] | None) -> str | None:
    if not index:
        return None
    positioned_words = [
        (position, word)
        for word, positions in index.items()
        for position in positions
    ]
    return " ".join(word for _, word in sorted(positioned_words))


def _doi(value: str | None) -> str | None:
    if value and value.startswith("https://doi.org/"):
        return value.removeprefix("https://doi.org/")
    return value


def _parse_work(work: dict[str, Any]) -> AcademicResult:
    doi = _doi(work.get("doi"))
    source_url = work.get("id") or (f"https://doi.org/{doi}" if doi else "")
    return AcademicResult(
        title=work.get("title") or work.get("display_name") or "",
        authors=[
            authorship.get("author", {}).get("display_name", "")
            for authorship in work.get("authorships", [])
            if authorship.get("author", {}).get("display_name")
        ],
        year=work.get("publication_year"),
        doi=doi,
        abstract=_abstract_from_inverted_index(work.get("abstract_inverted_index")),
        source="OpenAlex",
        source_url=source_url,
        retrieval_date=utc_today(),
    )


class OpenAlexClient(BaseAcademicClient):
    def __init__(self, *, mailto: str | None = None) -> None:
        super().__init__("OpenAlex")
        self.mailto = mailto if mailto is not None else get_settings().openalex_mailto

    def search(self, query: str, limit: int = 10) -> list[AcademicResult]:
        self._validate_search(query, limit)
        params: dict[str, str | int] = {"search": query, "per-page": limit}
        if self.mailto:
            params["mailto"] = self.mailto
        payload = self._get_json(OPENALEX_WORKS_URL, params)
        return [_parse_work(work) for work in payload.get("results", [])]
