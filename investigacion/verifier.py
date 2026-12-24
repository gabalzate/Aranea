"""Deterministic, fail-closed verification of claimed citations."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

from .crossref import CrossrefClient
from .europe_pmc import EuropePMCClient
from .models import AcademicResult
from .pubmed import PubMedClient


class CitationClaim(BaseModel):
    """Bibliographic text asserted by a model or other untrusted caller."""

    doi: str | None = None
    pmid: str | None = None
    title: str | None = None
    authors: list[str] | None = None


class FieldDifference(BaseModel):
    """The claimed and authoritative values for one inconsistent field."""

    field: Literal["title", "authors"]
    claimed: str | list[str] | None
    authoritative: str | list[str]


class CitationVerification(BaseModel):
    """A verification verdict backed only by an authoritative resolution."""

    status: Literal["verified", "mismatch", "pending"]
    claim: CitationClaim
    canonical: AcademicResult | None = None
    differences: list[FieldDifference] = Field(default_factory=list)
    detail: str


def _normalized_text(value: str) -> str:
    """Ignore case, punctuation and whitespace without interpreting content."""

    return " ".join(re.sub(r"[^\w]+", " ", value.casefold(), flags=re.UNICODE).split())


def _normalized_authoritative_text(value: str) -> str:
    """Ignore presentational JATS/HTML tags in authoritative metadata."""

    return _normalized_text(re.sub(r"<[^>]+>", "", value))


class CitationVerifier:
    """Resolve identifiers and compare claims with source-backed metadata."""

    def __init__(
        self,
        *,
        crossref: CrossrefClient | None = None,
        pubmed: PubMedClient | None = None,
        europe_pmc: EuropePMCClient | None = None,
    ) -> None:
        self.crossref = crossref or CrossrefClient()
        self.pubmed = pubmed or PubMedClient()
        self.europe_pmc = europe_pmc or EuropePMCClient()

    def verify(self, claim: CitationClaim) -> CitationVerification:
        """Return verified/mismatch only after a matching identifier resolves."""

        failures: list[str] = []
        doi = claim.doi.strip() if claim.doi else ""
        pmid = claim.pmid.strip() if claim.pmid else ""

        if doi:
            try:
                canonical = self.crossref.resolve(doi)
                self._require_matching_resolution(canonical, doi=doi)
            except Exception as exc:
                # External resolution is a trust boundary: all failures stay pending.
                failures.append(str(exc))
            else:
                return self._compare(claim, canonical)

        if pmid:
            for client in (self.pubmed, self.europe_pmc):
                try:
                    canonical = client.resolve(pmid)
                    self._require_matching_resolution(canonical, pmid=pmid)
                except Exception as exc:
                    failures.append(str(exc))
                else:
                    return self._compare(claim, canonical)

        if not failures:
            failures.append("no DOI or PMID was provided")
        return CitationVerification(
            status="pending",
            claim=claim,
            detail="; ".join(failures),
        )

    @staticmethod
    def _require_matching_resolution(
        canonical: AcademicResult,
        *,
        doi: str = "",
        pmid: str = "",
    ) -> None:
        """Reject empty or wrong-identifier records instead of trusting them."""

        if not canonical.title.strip():
            raise ValueError(f"{canonical.source} returned no authoritative title")
        if doi and (canonical.doi or "").casefold() != doi.casefold():
            raise ValueError(f"{canonical.source} returned a different DOI")
        if pmid and (canonical.pmid or "") != pmid:
            raise ValueError(f"{canonical.source} returned a different PMID")

    @staticmethod
    def _compare(
        claim: CitationClaim, canonical: AcademicResult
    ) -> CitationVerification:
        differences: list[FieldDifference] = []
        if (
            claim.title is not None
            and _normalized_text(claim.title)
            != _normalized_authoritative_text(canonical.title)
        ):
            differences.append(
                FieldDifference(
                    field="title",
                    claimed=claim.title,
                    authoritative=canonical.title,
                )
            )
        if claim.authors is not None and [
            _normalized_text(author) for author in claim.authors
        ] != [
            _normalized_authoritative_text(author) for author in canonical.authors
        ]:
            differences.append(
                FieldDifference(
                    field="authors",
                    claimed=claim.authors,
                    authoritative=canonical.authors,
                )
            )

        status = "mismatch" if differences else "verified"
        return CitationVerification(
            status=status,
            claim=claim,
            canonical=canonical,
            differences=differences,
            detail=(
                "claimed metadata differs from the authoritative record"
                if differences
                else "identifier and claimed metadata match the authoritative record"
            ),
        )
