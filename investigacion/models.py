"""Structured metadata shared by all academic search clients."""

from datetime import UTC, date, datetime

from pydantic import BaseModel, Field, computed_field


def utc_today() -> date:
    return datetime.now(UTC).date()


class AcademicResult(BaseModel):
    """Source-backed bibliographic metadata retrieved from an open index."""

    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    doi: str | None = None
    pmid: str | None = None
    abstract: str | None = None
    source: str
    source_url: str
    retrieval_date: date

    @computed_field
    @property
    def supporting_passage(self) -> str | None:
        """Return the source-provided abstract as verification support."""

        return self.abstract
