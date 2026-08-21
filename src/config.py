"""Application configuration loaded from environment variables and `.env`."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _wildcard_origin_to_regex(pattern: str) -> str:
    """Convert an origin pattern with ``*`` wildcards into a full-match regex."""
    parts: list[str] = []
    for chunk in pattern.split("*"):
        parts.append(re.escape(chunk))
    return "^" + ".*".join(parts) + "$"


class Settings(BaseSettings):
    """Environment-backed settings for the recommendation service."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    groq_api_key: str = Field(
        default="",
        validation_alias="GROQ_API_KEY",
        description="Groq API key from https://console.groq.com/keys",
    )
    groq_model: str = Field(
        # llama-3.3-70b-versatile was shut down by Groq on 2026-08-16 (HTTP 404).
        default="openai/gpt-oss-120b",
        validation_alias="GROQ_MODEL",
    )
    hf_dataset_name: str = Field(
        default="ManikaSaini/zomato-restaurant-recommendation",
        validation_alias="HF_DATASET_NAME",
    )
    max_candidates: int = Field(default=30, validation_alias="MAX_CANDIDATES", ge=1)
    top_k: int = Field(default=5, validation_alias="TOP_K", ge=1)
    data_cache_path: Path = Field(
        default=Path("data/processed/restaurants.parquet"),
        validation_alias="DATA_CACHE_PATH",
    )
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        validation_alias="CORS_ORIGINS",
        description=(
            "Comma-separated browser origins allowed to call the API. "
            "Supports wildcards for Vercel previews, e.g. https://*.vercel.app"
        ),
    )

    def cors_origin_list(self) -> list[str]:
        """Parse CORS_ORIGINS into exact origin URLs (entries without ``*``)."""
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip() and "*" not in origin.strip()
        ]

    def cors_origin_regex(self) -> str | None:
        """Build an ``allow_origin_regex`` from wildcard entries in CORS_ORIGINS."""
        patterns = [
            _wildcard_origin_to_regex(origin.strip())
            for origin in self.cors_origins.split(",")
            if origin.strip() and "*" in origin.strip()
        ]
        if not patterns:
            return None
        return "|".join(f"(?:{pattern})" for pattern in patterns)

    @field_validator("groq_api_key", mode="before")
    @classmethod
    def require_groq_api_key(cls, value: object) -> str:
        if value is None or (isinstance(value, str) and not value.strip()):
            raise ValueError(
                "GROQ_API_KEY is missing or empty. "
                "Copy .env.example to .env and set your key from "
                "https://console.groq.com/keys"
            )
        return str(value).strip()

    @model_validator(mode="after")
    def clamp_top_k_to_max_candidates(self) -> "Settings":
        if self.top_k > self.max_candidates:
            self.top_k = self.max_candidates
        return self

    def resolved_data_cache_path(self) -> Path:
        path = self.data_cache_path
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        return path


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()


def __getattr__(name: str):
    if name == "settings":
        return get_settings()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
