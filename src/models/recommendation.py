"""Recommendation response models."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from src.models.restaurant import Restaurant


class Recommendation(BaseModel):
    """A single ranked recommendation with an LLM explanation."""

    restaurant: Restaurant
    rank: int = Field(..., ge=1)
    explanation: str = ""


class RecommendationResponse(BaseModel):
    """Full response returned by the recommendation pipeline."""

    recommendations: list[Recommendation] = Field(default_factory=list)
    summary: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    message: str | None = Field(
        default=None,
        description="User-facing message when results are empty or filters were relaxed",
    )
