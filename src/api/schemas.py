"""HTTP request/response schemas for the recommendation API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from src.models.preferences import UserPreferences
from src.models.recommendation import Recommendation, RecommendationResponse
from src.models.restaurant import Restaurant

__all__ = [
    "UserPreferences",
    "Restaurant",
    "Recommendation",
    "RecommendationResponse",
    "HealthResponse",
    "ErrorBody",
]


class HealthResponse(BaseModel):
    """Payload for GET /health (liveness). Readiness is in ``store_loaded``."""

    status: Literal["ok", "starting", "unavailable"]
    store_loaded: bool
    recommender_ready: bool
    restaurant_count: int = 0
    model: str | None = None


class ErrorBody(BaseModel):
    """User-facing error payload nested under FastAPI ``detail``."""

    message: str = Field(..., description="Safe message the frontend can render")
