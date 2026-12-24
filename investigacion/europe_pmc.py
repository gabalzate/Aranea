"""Europe PMC academic literature search."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from .http import BaseAcademicClient
from .models import AcademicResult, utc_today


EUROPE_PMC_SEARCH_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"


def _year(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _parse_result(item: dict[str, Any]) -> AcademicResult:
    authors = item.get("authorList", {}).get("author", [])
    journal = item.get("journalInfo", {}).get("journal", {})
    source_id = str(item.get("id", ""))
    source_code = str(item.get("source", "MED"))
    source_url = (
        f"https://europepmc.org/article/{quote(source_code, safe='')}/"
        f"{quote(source_id, safe='')}"
    )
    return AcademicResult(
        title=item.get("title") or "",
        authors=[
            author.get("fullName", "") for author in authors if author.get("fullName")
        ],
        year=_year(item.get("pubYear")),
        venue=journal.get("title") or item.get("journalTitle"),
        doi=item.get("doi"),
        pmid=item.get("pmid") or (source_id if source_code == "MED" else None),
        abstract=item.get("abstractText"),
        source="Europe PMC",
        source_url=source_url,
        retrieval_date=utc_today(),
    )


class EuropePMCClient(BaseAcademicClient):
    def __init__(self) -> None:
        super().__init__("Europe PMC")

    def search(self, query: str, limit: int = 10) -> list[AcademicResult]:
        self._validate_search(query, limit)
        payload = self._get_json(
            EUROPE_PMC_SEARCH_URL,
            {"query": query, "format": "json", "pageSize": limit},
        )
        return [
            _parse_result(item)
            for item in payload.get("resultList", {}).get("result", [])
        ]

    def resolve(self, pmid: str) -> AcademicResult:
        """Resolve one PMID, retaining Europe PMC's abstract when present."""

        pmid = pmid.strip()
        if not pmid:
            raise ValueError("pmid must not be empty")
        payload = self._get_json(
            EUROPE_PMC_SEARCH_URL,
            {"query": f"EXT_ID:{pmid}", "format": "json", "pageSize": 1},
        )
        results = payload.get("resultList", {}).get("result", [])
        item = next(
            (
                item
                for item in results
                if str(item.get("pmid") or item.get("id") or "") == pmid
            ),
            None,
        )
        if item is None:
            raise AcademicSearchError(
                f"Europe PMC PMID {pmid} was not found",
                source=self.source,
                status_code=404,
            )
        return _parse_result(item)
