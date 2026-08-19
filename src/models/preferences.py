"""User preference models."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

# Soft-signal cap for Groq prompts (edge case UI-10).
ADDITIONAL_PREFERENCES_MAX_LENGTH = 500


class UserPreferences(BaseModel):
    """Structured preferences collected from the user."""

    location: str = Field(..., min_length=1, description="City or locality")
    budget: Literal["low", "medium", "high"]
    cuisine: str = Field(
        default="",
        description="Cuisine preference; empty means any cuisine",
    )
    min_rating: float = Field(default=0.0, ge=0.0, le=5.0)
    additional_preferences: str | None = Field(
        default=None,
        description="Free-text soft signals passed to the LLM (not hard-filtered)",
    )
    additional_preferences_truncated: bool = Field(
        default=False,
        exclude=True,
        description="True when additional_preferences was capped at the max length",
    )

    @model_validator(mode="before")
    @classmethod
    def mark_truncated_extras(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        extras = data.get("additional_preferences")
        if isinstance(extras, str) and len(extras.strip()) > ADDITIONAL_PREFERENCES_MAX_LENGTH:
            data = dict(data)
            data["additional_preferences_truncated"] = True
        return data

    @field_validator("location", "cuisine", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("additional_preferences", mode="before")
    @classmethod
    def normalize_additional(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return None
            if len(text) > ADDITIONAL_PREFERENCES_MAX_LENGTH:
                return text[:ADDITIONAL_PREFERENCES_MAX_LENGTH]
            return text
        return value

    @field_validator("budget", mode="before")
    @classmethod
    def normalize_budget(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value
