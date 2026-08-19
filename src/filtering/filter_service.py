"""Structured restaurant filtering with progressive fallback."""

from __future__ import annotations

import logging
import os
from typing import Any

import pandas as pd
from pydantic import BaseModel, Field

from src.ingestion.preprocessor import assign_budget_band, dedupe_restaurant_frame
from src.models.preferences import UserPreferences
from src.models.restaurant import Restaurant
from src.store.restaurant_store import RestaurantStore

logger = logging.getLogger(__name__)

# Common location aliases (dataset is Bangalore-centric).
LOCATION_ALIASES: dict[str, set[str]] = {
    "bangalore": {"bangalore", "bengaluru", "bengalooru"},
    "bengaluru": {"bangalore", "bengaluru", "bengalooru"},
    "bengalooru": {"bangalore", "bengaluru", "bengalooru"},
}
CITY_QUERY_ALIASES = {"bangalore", "bengaluru", "bengalooru"}

# When the user sets a minimum rating, keep a window above it instead of
# always returning the city-wide 4.8s. Widen only if the window is too small.
RATING_BAND_WIDTH = 0.5
RATING_BAND_STEP = 0.3
# Only widen the rating window if it would leave too few places to show.
MIN_RATING_WINDOW_SIZE = 5


class FilterResult(BaseModel):
    """Candidates plus filter metadata for the orchestrator / UI."""

    candidates: list[Restaurant] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    message: str | None = None

    def __len__(self) -> int:
        return len(self.candidates)


class FilterService:
    """Narrow the restaurant catalog to relevant candidates before Groq ranking."""

    def __init__(
        self,
        store: RestaurantStore | pd.DataFrame,
        *,
        max_candidates: int | None = None,
    ) -> None:
        if isinstance(store, RestaurantStore):
            self._df = store.to_dataframe()
        else:
            self._df = store.copy()

        if max_candidates is None:
            max_candidates = int(os.getenv("MAX_CANDIDATES", "30"))
        if max_candidates < 1:
            raise ValueError("max_candidates must be >= 1")
        self._max_candidates = max_candidates

        if "budget_band" not in self._df.columns and "cost_for_two" in self._df.columns:
            self._df["budget_band"] = self._df["cost_for_two"].map(assign_budget_band)

    def filter(self, preferences: UserPreferences) -> FilterResult:
        """
        Apply hard filters, then progressively relax constraints if needed.

        Cuisine and min_rating stay hard when the user set them, so changing
        those controls actually changes the candidate set. Budget may relax
        when it is the only thing blocking matches. Cuisine relaxes only when
        it looks like a typo (no restaurant in the catalog serves it).
        ``additional_preferences`` is never used as a hard filter.
        """
        base_filters = ["location"]
        optional: list[str] = []
        if preferences.cuisine:
            optional.append("cuisine")
        optional.append("budget")
        if preferences.min_rating > 0:
            optional.append("rating")

        applied = base_filters + optional
        mask = self._apply_filters(self._df, preferences, apply=set(applied))
        relaxed: list[str] = []
        frame = self._df.loc[mask]

        if frame.empty and "budget" in applied:
            relaxed.append("budget")
            applied = [f for f in applied if f != "budget"]
            mask = self._apply_filters(self._df, preferences, apply=set(applied))
            frame = self._df.loc[mask]
            logger.info("Relaxed filter 'budget'; remaining candidates: %s", len(frame))

        if (
            frame.empty
            and "cuisine" in applied
            and preferences.cuisine
            and not self._cuisine_exists_in_catalog(preferences.cuisine)
        ):
            relaxed.append("cuisine")
            applied = [f for f in applied if f != "cuisine"]
            mask = self._apply_filters(self._df, preferences, apply=set(applied))
            frame = self._df.loc[mask]
            logger.info("Relaxed unknown cuisine '%s'; remaining candidates: %s", preferences.cuisine, len(frame))

        candidates = self._to_candidates(frame, min_rating=preferences.min_rating)
        metadata = {
            "candidates_considered": len(candidates),
            "filters_applied": applied,
            "relaxed_filters": relaxed,
            "additional_preferences": preferences.additional_preferences,
            "max_candidates": self._max_candidates,
        }

        if not candidates:
            message = (
                "No restaurants matched your preferences. "
                "Try a different location, another cuisine, or a lower rating threshold."
            )
            return FilterResult(candidates=[], metadata=metadata, message=message)

        message = None
        if relaxed:
            message = (
                "Few exact matches were found, so some filters were relaxed: "
                + ", ".join(relaxed)
                + "."
            )

        return FilterResult(candidates=candidates, metadata=metadata, message=message)

    def _apply_filters(
        self,
        df: pd.DataFrame,
        preferences: UserPreferences,
        *,
        apply: set[str],
    ) -> pd.Series:
        mask = pd.Series(True, index=df.index)

        if "location" in apply:
            mask &= self._location_mask(df, preferences.location)
        if "cuisine" in apply and preferences.cuisine:
            mask &= self._cuisine_mask(df, preferences.cuisine)
        if "budget" in apply:
            mask &= self._budget_mask(df, preferences.budget)
        if "rating" in apply and preferences.min_rating > 0:
            mask &= self._rating_mask(df, preferences.min_rating)

        return mask.fillna(False)

    def _location_mask(self, df: pd.DataFrame, location: str) -> pd.Series:
        needle = location.strip().lower()
        aliases = LOCATION_ALIASES.get(needle, {needle})

        parts: list[pd.Series] = []
        if "location" in df.columns:
            series = df["location"].fillna("").astype(str).str.strip().str.lower()
            col_mask = pd.Series(False, index=df.index)
            for alias in aliases:
                if len(alias) >= 3:
                    col_mask |= series.str.contains(alias, regex=False)
                else:
                    col_mask |= series == alias
            parts.append(col_mask)

        # listed_in_city is a Zomato listing zone, not the restaurant neighborhood.
        # Exact match only so "Koramangala" does not pull every nearby 4.9.
        if "listed_in_city" in df.columns:
            listed = df["listed_in_city"].fillna("").astype(str).str.strip().str.lower()
            listed_mask = pd.Series(False, index=df.index)
            for alias in aliases:
                listed_mask |= listed == alias
            parts.append(listed_mask)

        # `city` is a coarse label (often "Bangalore" for every row). Only use it
        # for city-level queries so neighborhood searches stay local.
        if "city" in df.columns:
            city_series = df["city"].fillna("").astype(str).str.strip().str.lower()
            city_mask = pd.Series(False, index=df.index)
            if aliases & CITY_QUERY_ALIASES or needle in set(city_series.unique()):
                for alias in aliases:
                    city_mask |= city_series == alias
            parts.append(city_mask)

        if not parts:
            return pd.Series(False, index=df.index)

        combined = parts[0]
        for part in parts[1:]:
            combined |= part
        return combined

    def _cuisine_mask(self, df: pd.DataFrame, cuisine: str) -> pd.Series:
        needle = cuisine.strip().lower()
        if not needle:
            return pd.Series(True, index=df.index)
        series = df["cuisine"].fillna("").astype(str).str.lower()
        # Token match: "Pizza" hits "Italian, Pizza". Substring match: "North Indian"
        # hits "North Indian, Mughlai".
        normalized = "," + series.str.replace(r"\s*,\s*", ",", regex=True).str.strip() + ","
        token_hit = normalized.str.contains("," + needle + ",", regex=False, na=False)
        substring_hit = series.str.contains(needle, regex=False, na=False)
        return token_hit | substring_hit

    def _cuisine_exists_in_catalog(self, cuisine: str) -> bool:
        if self._df.empty or "cuisine" not in self._df.columns:
            return False
        return bool(self._cuisine_mask(self._df, cuisine).any())

    def _budget_mask(self, df: pd.DataFrame, budget: str) -> pd.Series:
        band = budget.strip().lower()
        if "budget_band" in df.columns:
            return df["budget_band"].fillna("").astype(str).str.lower() == band
        # Fallback: compute from cost_for_two on the fly.
        return df["cost_for_two"].map(assign_budget_band).fillna("").astype(str).str.lower() == band

    def _rating_mask(self, df: pd.DataFrame, min_rating: float) -> pd.Series:
        ratings = pd.to_numeric(df["rating"], errors="coerce")
        return ratings >= min_rating

    def _to_candidates(self, frame: pd.DataFrame, *, min_rating: float = 0.0) -> list[Restaurant]:
        if frame.empty:
            return []

        working = frame.copy()
        working["_rating_sort"] = pd.to_numeric(working["rating"], errors="coerce")
        # Collapse duplicate Zomato listings of the same venue; keep the
        # highest-rated row so one place is not suggested 4–5 times.
        working = working.sort_values(
            by=["_rating_sort", "name"],
            ascending=[False, True],
            na_position="last",
        )
        working = working.drop_duplicates(subset=["restaurant_id"], keep="first")
        working = dedupe_restaurant_frame(working)
        working["_rating_sort"] = pd.to_numeric(working["rating"], errors="coerce")
        working = self._select_rating_window(working, min_rating=min_rating)
        working = working.head(self._max_candidates)
        working = working.drop(columns=["_rating_sort"], errors="ignore")

        restaurants: list[Restaurant] = []
        for record in working.to_dict(orient="records"):
            restaurants.append(Restaurant.from_record(record))
        return restaurants

    def _select_rating_window(self, frame: pd.DataFrame, *, min_rating: float) -> pd.DataFrame:
        """
        Prefer restaurants near the selected minimum rating.

        min_rating is still a floor (applied earlier). Without a window, sorting
        by rating descending always surfaces the same 4.7–4.9 places.
        """
        if frame.empty:
            return frame
        if "_rating_sort" not in frame.columns:
            frame = frame.copy()
            frame["_rating_sort"] = pd.to_numeric(frame["rating"], errors="coerce")

        if min_rating <= 0:
            return frame.sort_values(
                by=["_rating_sort", "name"],
                ascending=[False, True],
                na_position="last",
            )

        ratings = frame["_rating_sort"]
        rated_count = int(ratings.notna().sum())
        selected_index = frame.index[ratings.notna()]
        width = RATING_BAND_WIDTH
        needed = min(self._max_candidates, MIN_RATING_WINDOW_SIZE)
        while True:
            cap = min_rating + width
            in_window = ratings.notna() & (ratings <= cap)
            selected_index = frame.index[in_window]
            if (
                len(selected_index) >= needed
                or len(selected_index) >= rated_count
                or cap >= 5.0
            ):
                break
            width += RATING_BAND_STEP

        chosen = frame.loc[selected_index].copy()
        chosen["_distance"] = (chosen["_rating_sort"] - min_rating).abs()
        chosen = chosen.sort_values(
            by=["_distance", "_rating_sort", "name"],
            ascending=[True, False, True],
            na_position="last",
        )
        return chosen.drop(columns=["_distance"])
