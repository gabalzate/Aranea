"""Resolve source-backed supporting passages without framework dependencies."""

from __future__ import annotations

from difflib import SequenceMatcher
from html import unescape
import re

from .crossref import CrossrefClient
from .europe_pmc import EuropePMCClient
from .openalex import OpenAlexClient


def _plain_text(value: str | None) -> str:
    """Strip presentational markup and normalize whitespace."""

    if not value:
        return ""
    without_markup = re.sub(r"<[^>]+>", "", value)
    return " ".join(unescape(without_markup).split())


def _normalized_title(value: str) -> str:
    text = _plain_text(value).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", text, flags=re.UNICODE).split())


def _titles_match(expected: str, candidate: str) -> bool:
    expected_normalized = _normalized_title(expected)
    candidate_normalized = _normalized_title(candidate)
    if not expected_normalized or not candidate_normalized:
        return False
    return expected_normalized == candidate_normalized or SequenceMatcher(
        None, expected_normalized, candidate_normalized
    ).ratio() >= 0.9


def resolver_pasaje(
    doi: str | None = None,
    pmid: str | None = None,
    title: str | None = None,
) -> str:
    """Return the first source abstract matching the supplied citation."""

    doi = doi.strip() if doi else ""
    title = title.strip() if title else ""

    if doi:
        try:
            passage = _plain_text(CrossrefClient().resolve(doi).supporting_passage)
        except Exception:
            passage = ""
        if passage:
            return passage

    if title and doi:
        try:
            results = OpenAlexClient().search(title)
        except Exception:
            results = []
        for result in results:
            if (result.doi or "").casefold() == doi.casefold():
                passage = _plain_text(result.supporting_passage)
                if passage:
                    return passage

    if title:
        try:
            results = EuropePMCClient().search(title)
        except Exception:
            results = []
        for result in results:
            if _titles_match(title, result.title):
                passage = _plain_text(result.supporting_passage)
                if passage:
                    return passage

    return ""
