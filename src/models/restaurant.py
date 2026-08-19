"""Restaurant domain model."""

from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import BaseModel, field_validator


def venue_identity(name: str | None, location: str | None) -> str:
    """Stable key for the same restaurant listed under different source IDs."""
    return f"{(name or '').strip().lower()}|{(location or '').strip().lower()}"


class Restaurant(BaseModel):
    """Normalized restaurant record used across filtering and recommendations."""

    restaurant_id: str
    name: str
    location: str
    cuisine: str
    rating: float | None = None
    cost_for_two: int | None = None
    budget_band: Literal["low", "medium", "high"] | None = None
    city: str | None = None
    listed_in_city: str | None = None

    @field_validator("rating", mode="before")
    @classmethod
    def coerce_rating(cls, value: object) -> float | None:
        if value is None:
            return None
        try:
            rating = float(value)  # type: ignore[arg-type]
            if math.isnan(rating):
                return None
            return rating
        except (TypeError, ValueError):
            return None

    @field_validator("cost_for_two", mode="before")
    @classmethod
    def coerce_cost(cls, value: object) -> int | None:
        if value is None:
            return None
        try:
            cost = float(value)  # type: ignore[arg-type]
            if math.isnan(cost):
                return None
            return int(round(cost))
        except (TypeError, ValueError):
            return None

    def venue_key(self) -> str:
        """Identity used to collapse duplicate listings of the same venue."""
        return venue_identity(self.name, self.location)

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> "Restaurant":
        """Build a Restaurant from a store/DataFrame row dict."""
        return cls.model_validate(record)
