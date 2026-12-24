"""Crossref academic literature search and DOI resolution."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from .http import BaseAcademicClient
from .models import AcademicResult, utc_today


CROSSREF_WORKS_URL = "https://api.crossref.org/works"


def _year(item: dict[str, Any]) -> int | None:
    for field in ("published", "published-print", "published-online", "issued"):
        date_parts = item.get(field, {}).get("date-parts", [])
        if date_parts and date_parts[0]:
            return date_parts[0][0]
    return None


def _author_name(author: dict[str, Any]) -> str:
    return " ".join(
        part for part in (author.get("given"), author.get("family")) if part
    )


def _parse_work(item: dict[str, Any]) -> AcademicResult:
    titles = item.get("title") or []
    venues = item.get("container-title") or []
    authors = [_author_name(author) for author in item.get("author", [])]
    doi = item.get("DOI")
    return AcademicResult(
        title=titles[0] if titles else "",
        authors=[author for author in authors if author],
        year=_year(item),
        venue=venues[0] if venues else None,
        doi=doi,
        abstract=item.get("abstract"),
        source="Crossref",
        source_url=item.get("URL") or (f"https://doi.org/{doi}" if doi else ""),
        retrieval_date=utc_today(),
    )


class CrossrefClient(BaseAcademicClient):
    def __init__(self) -> None:
        super().__init__("Crossref")

    def search(self, query: str, limit: int = 10) -> list[AcademicResult]:
        self._validate_search(query, limit)
        payload = self._get_json(
            CROSSREF_WORKS_URL, {"query": query, "rows": limit}
        )
        return [_parse_work(item) for item in payload.get("message", {}).get("items", [])]

    def resolve(self, doi: str) -> AcademicResult:
        if not doi.strip():
            raise ValueError("doi must not be empty")
        url = f"{CROSSREF_WORKS_URL}/{quote(doi, safe='')}"
        payload = self._get_json(url, {})
        return _parse_work(payload.get("message", {}))
