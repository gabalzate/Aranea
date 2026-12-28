"""Shared HTTP retry behavior for academic index clients."""

from __future__ import annotations

import time
from typing import Any

import httpx


class AcademicSearchError(RuntimeError):
    """A permanent academic-index request or response failure."""

    def __init__(
        self,
        message: str,
        *,
        source: str,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.source = source
        self.status_code = status_code


def _request_json(
    request,
    *,
    source: str,
    max_attempts: int,
    backoff_seconds: float,
) -> dict[str, Any]:
    """Run an HTTP request with bounded retries and typed response errors."""

    for attempt in range(max_attempts):
        try:
            response = request()
        except httpx.HTTPError as exc:
            raise AcademicSearchError(
                f"{source} request failed: {type(exc).__name__}", source=source
            ) from exc

        retryable = response.status_code == 429 or response.status_code >= 500
        if retryable and attempt + 1 < max_attempts:
            time.sleep(backoff_seconds * (2**attempt))
            continue
        if not response.is_success:
            raise AcademicSearchError(
                f"{source} request failed with HTTP {response.status_code}",
                source=source,
                status_code=response.status_code,
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise AcademicSearchError(
                f"{source} returned invalid JSON", source=source
            ) from exc
        if not isinstance(payload, dict):
            raise AcademicSearchError(
                f"{source} returned a non-object JSON response", source=source
            )
        return payload

    raise AssertionError("retry loop must return or raise")


def get_json(
    client: httpx.Client,
    url: str,
    *,
    params: dict[str, str | int],
    source: str,
    max_attempts: int = 3,
    backoff_seconds: float = 0.5,
) -> dict[str, Any]:
    """GET JSON, retrying HTTP 429 and 5xx with bounded exponential backoff."""

    return _request_json(
        lambda: client.get(url, params=params),
        source=source,
        max_attempts=max_attempts,
        backoff_seconds=backoff_seconds,
    )


def post_json(
    client: httpx.Client,
    url: str,
    *,
    payload: dict[str, Any],
    source: str,
    max_attempts: int = 3,
    backoff_seconds: float = 0.5,
) -> dict[str, Any]:
    """POST JSON using the same retry and error policy as academic GETs."""

    return _request_json(
        lambda: client.post(url, json=payload),
        source=source,
        max_attempts=max_attempts,
        backoff_seconds=backoff_seconds,
    )


class BaseAcademicClient:
    """Create short-lived httpx clients and apply common retry settings."""

    def __init__(self, source: str) -> None:
        self.source = source

    def _get_json(self, url: str, params: dict[str, str | int]) -> dict[str, Any]:
        with httpx.Client(
            timeout=30,
            headers={"User-Agent": "ARANEA-investigacion/0.1"},
        ) as client:
            return get_json(client, url, params=params, source=self.source)

    @staticmethod
    def _validate_search(query: str, limit: int) -> None:
        if not query.strip():
            raise ValueError("query must not be empty")
        if limit < 1:
            raise ValueError("limit must be at least 1")
