"""PubMed search through NCBI E-utilities."""

from __future__ import annotations

import re
import time
from typing import Any

from .http import BaseAcademicClient
from .models import AcademicResult, utc_today


EUTILITIES_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def _year(pubdate: str) -> int | None:
    match = re.search(r"\b(\d{4})\b", pubdate)
    return int(match.group(1)) if match else None


def _parse_summary(uid: str, record: dict[str, Any]) -> AcademicResult:
    doi = next(
        (
            item.get("value")
            for item in record.get("articleids", [])
            if item.get("idtype") == "doi"
        ),
        None,
    )
    return AcademicResult(
        title=record.get("title") or "",
        authors=[
            author.get("name", "")
            for author in record.get("authors", [])
            if author.get("name")
        ],
        year=_year(record.get("pubdate", "")),
        venue=record.get("fulljournalname") or record.get("source"),
        doi=doi,
        pmid=uid,
        source="PubMed",
        source_url=f"https://pubmed.ncbi.nlm.nih.gov/{uid}/",
        retrieval_date=utc_today(),
    )


class PubMedClient(BaseAcademicClient):
    def __init__(self) -> None:
        super().__init__("PubMed")

    def search(self, query: str, limit: int = 10) -> list[AcademicResult]:
        self._validate_search(query, limit)
        search_payload = self._get_json(
            f"{EUTILITIES_URL}/esearch.fcgi",
            {"db": "pubmed", "term": query, "retmode": "json", "retmax": limit},
        )
        ids = search_payload.get("esearchresult", {}).get("idlist", [])
        if not ids:
            return []

        # Stay below NCBI's three-requests-per-second limit without an API key.
        time.sleep(0.34)
        summary_payload = self._get_json(
            f"{EUTILITIES_URL}/esummary.fcgi",
            {"db": "pubmed", "id": ",".join(ids), "retmode": "json"},
        )
        result = summary_payload.get("result", {})
        return [
            _parse_summary(uid, result.get(uid, {}))
            for uid in result.get("uids", ids)
        ]

    def resolve(self, pmid: str) -> AcademicResult:
        """Resolve one PMID through NCBI's authoritative summary record."""

        pmid = pmid.strip()
        if not pmid:
            raise ValueError("pmid must not be empty")
        payload = self._get_json(
            f"{EUTILITIES_URL}/esummary.fcgi",
            {"db": "pubmed", "id": pmid, "retmode": "json"},
        )
        result = payload.get("result", {})
        record = result.get(pmid)
        if not isinstance(record, dict) or not record:
            raise AcademicSearchError(
                f"PubMed PMID {pmid} was not found",
                source=self.source,
                status_code=404,
            )
        return _parse_summary(pmid, record)
