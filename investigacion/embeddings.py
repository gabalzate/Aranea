"""Django-independent client for NaN's OpenAI-compatible embeddings API."""

from __future__ import annotations

from typing import Any

import httpx

from .config import Settings, get_settings
from .http import AcademicSearchError, post_json


class EmbeddingsClient:
    """Embed ordered text batches with the configured NaN embedding model."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.model = self.settings.nan_embedding_model

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one embedding per input text, preserving response indices."""

        if not texts:
            return []
        if any(not isinstance(text, str) or not text.strip() for text in texts):
            raise ValueError("texts must contain only non-empty strings")
        if not self.settings.has_nan_api_key:
            raise ValueError("NAN_API_KEY is required for embeddings")

        source = "NaN Embeddings"
        with httpx.Client(
            timeout=30,
            headers={
                "User-Agent": "ARANEA-investigacion/0.1",
                "Authorization": f"Bearer {self.settings.nan_api_key}",
            },
        ) as client:
            payload = post_json(
                client,
                f"{self.settings.nan_base_url.rstrip('/')}/embeddings",
                payload={"model": self.model, "input": texts},
                source=source,
            )
        return self._parse_vectors(payload, expected=len(texts))

    @staticmethod
    def _parse_vectors(
        payload: dict[str, Any], *, expected: int
    ) -> list[list[float]]:
        source = "NaN Embeddings"
        data = payload.get("data")
        if not isinstance(data, list) or len(data) != expected:
            raise AcademicSearchError(
                f"{source} returned an unexpected number of vectors", source=source
            )
        try:
            ordered = sorted(data, key=lambda item: item["index"])
            return [
                [float(value) for value in item["embedding"]] for item in ordered
            ]
        except (KeyError, TypeError, ValueError) as exc:
            raise AcademicSearchError(
                f"{source} returned malformed embedding data", source=source
            ) from exc
