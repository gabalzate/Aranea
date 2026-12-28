"""Runtime configuration loaded without importing Django."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path


DEFAULT_NAN_BASE_URL = "https://api.nan.builders/v1"
DEFAULT_NAN_MODEL = "qwen4-max"
DEFAULT_NAN_EMBEDDING_MODEL = "qwen3-embedding"
PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    """Application settings; the API key is deliberately excluded from repr."""

    nan_api_key: str | None = field(default=None, repr=False)
    nan_base_url: str = DEFAULT_NAN_BASE_URL
    nan_model: str = DEFAULT_NAN_MODEL
    openalex_mailto: str | None = None
    nan_embedding_model: str = DEFAULT_NAN_EMBEDDING_MODEL

    @property
    def has_nan_api_key(self) -> bool:
        """Return whether a non-empty key exists without exposing its value."""

        return bool(self.nan_api_key)


def _read_dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return values

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        name, _, raw_value = stripped.partition("=")
        value = raw_value.strip()
        if (
            len(value) >= 2
            and value[0] == value[-1]
            and value[0] in {"'", '"'}
        ):
            value = value[1:-1]
        values[name.strip()] = value
    return values


def get_settings(
    *,
    environ: Mapping[str, str] | None = None,
    env_file: str | Path | None = None,
) -> Settings:
    """Load settings, with existing environment variables taking precedence."""

    environment = os.environ if environ is None else environ
    dotenv_path = PROJECT_ROOT / ".env" if env_file is None else Path(env_file)
    file_values = _read_dotenv(dotenv_path)

    def value(name: str, default: str | None = None) -> str | None:
        if name in environment:
            return environment[name]
        return file_values.get(name, default)

    return Settings(
        nan_api_key=value("NAN_API_KEY"),
        nan_base_url=value("NAN_BASE_URL", DEFAULT_NAN_BASE_URL),
        nan_model=value("NAN_MODEL", DEFAULT_NAN_MODEL),
        nan_embedding_model=value(
            "NAN_EMBEDDING_MODEL", DEFAULT_NAN_EMBEDDING_MODEL
        ),
        openalex_mailto=value("OPENALEX_MAILTO"),
    )
