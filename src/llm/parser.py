"""Parse and validate Groq JSON ranking responses."""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

from src.llm.groq_client import GroqClient, GroqClientError
from src.llm.prompt_builder import PromptBuilder
from src.models.preferences import UserPreferences
from src.models.recommendation import Recommendation, RecommendationResponse
from src.models.restaurant import Restaurant

logger = logging.getLogger(__name__)

_JSON_FENCE_RE = re.compile(
    r"```(?:json)?\s*(\{.*?\})\s*```",
    re.DOTALL | re.IGNORECASE,
)


class ResponseParseError(Exception):
    """Raised when Groq output cannot be parsed into the expected schema."""


class ResponseParser:
    """Validate Groq JSON, reject hallucinated IDs, enrich, and build responses."""

    def __init__(self, *, top_k: int | None = None) -> None:
        if top_k is None:
            top_k = int(os.getenv("TOP_K", "5"))
        if top_k < 1:
            raise ValueError("top_k must be >= 1")
        self._top_k = top_k

    @property
    def top_k(self) -> int:
        return self._top_k

    def rank(
        self,
        preferences: UserPreferences,
        candidates: list[Restaurant],
        *,
        client: GroqClient,
        prompt_builder: PromptBuilder | None = None,
    ) -> RecommendationResponse:
        """
        Call Groq, parse JSON, retry once with stricter format on parse failure,
        then fall back to rating-sorted candidates if both attempts fail.
        """
        if not candidates:
            return RecommendationResponse(
                recommendations=[],
                summary=None,
                metadata={
                    "candidates_considered": 0,
                    "degraded_mode": False,
                    "source": "empty_candidates",
                },
                message="No restaurant candidates available to rank.",
            )

        builder = prompt_builder or PromptBuilder(top_k=self._top_k)
        filter_meta_base = {
            "candidates_considered": len(candidates),
            "top_k": min(self._top_k, len(candidates)),
        }

        # Attempt 1: normal prompt. Client already retries transient API errors once.
        try:
            messages = builder.build_messages(preferences, candidates, strict=False)
            raw = client.complete(messages)
        except GroqClientError as api_error:
            logger.warning("Groq API failed after retries: %s", api_error)
            return self.fallback_by_rating(
                candidates,
                preferences,
                metadata={
                    **filter_meta_base,
                    "groq_attempts": 1,
                    "degraded_mode": True,
                    "fallback_reason": str(api_error),
                },
            )

        try:
            return self.parse(
                raw,
                candidates,
                preferences,
                metadata={
                    **filter_meta_base,
                    "groq_attempts": 1,
                    "degraded_mode": False,
                },
            )
        except ResponseParseError as first_parse_error:
            logger.warning("Groq JSON parse attempt 1 failed: %s", first_parse_error)

        # Attempt 2: stricter format instructions after parse failure.
        try:
            messages = builder.build_messages(preferences, candidates, strict=True)
            raw = client.complete(messages)
            return self.parse(
                raw,
                candidates,
                preferences,
                metadata={
                    **filter_meta_base,
                    "groq_attempts": 2,
                    "degraded_mode": False,
                },
            )
        except (ResponseParseError, GroqClientError) as second_error:
            logger.warning(
                "Groq ranking failed twice (%s); using rating fallback",
                second_error,
            )
            return self.fallback_by_rating(
                candidates,
                preferences,
                metadata={
                    **filter_meta_base,
                    "groq_attempts": 2,
                    "degraded_mode": True,
                    "fallback_reason": str(second_error),
                },
            )

    def parse(
        self,
        content: str,
        candidates: list[Restaurant],
        preferences: UserPreferences,
        *,
        metadata: dict[str, Any] | None = None,
        backfill: bool = True,
    ) -> RecommendationResponse:
        """
        Parse JSON into RecommendationResponse.

        Raises ResponseParseError on malformed JSON or missing recommendations key.
        Hallucinated IDs are stripped (with warnings); partial valid lists succeed.
        """
        data = self._load_json(content)
        if not isinstance(data, dict):
            raise ResponseParseError("JSON root must be an object")

        if "recommendations" not in data:
            raise ResponseParseError("JSON missing required key 'recommendations'")

        raw_recs = data.get("recommendations")
        if raw_recs is None:
            raise ResponseParseError("'recommendations' must not be null")
        if not isinstance(raw_recs, list):
            raise ResponseParseError("'recommendations' must be a list")

        by_id = {r.restaurant_id: r for r in candidates}
        valid_ids = set(by_id)
        seen_ids: set[str] = set()
        seen_venues: set[str] = set()
        hallucinated: list[str] = []
        parsed_rows: list[tuple[str, str]] = []

        for item in raw_recs:
            if not isinstance(item, dict):
                logger.warning("Skipping non-object recommendation entry: %r", item)
                continue
            restaurant_id = item.get("restaurant_id")
            if restaurant_id is None:
                logger.warning("Skipping recommendation without restaurant_id: %r", item)
                continue
            restaurant_id = str(restaurant_id).strip()
            if restaurant_id not in valid_ids:
                hallucinated.append(restaurant_id)
                logger.warning("Hallucinated restaurant_id rejected: %s", restaurant_id)
                continue
            if restaurant_id in seen_ids:
                logger.warning("Duplicate restaurant_id skipped: %s", restaurant_id)
                continue
            restaurant = by_id[restaurant_id]
            venue_key = restaurant.venue_key()
            if venue_key in seen_venues:
                logger.warning(
                    "Duplicate venue skipped: %s (%s) in %s",
                    restaurant.name,
                    restaurant_id,
                    restaurant.location,
                )
                continue
            seen_ids.add(restaurant_id)
            seen_venues.add(venue_key)
            explanation = item.get("explanation")
            explanation_text = (
                str(explanation).strip() if explanation is not None else ""
            )
            parsed_rows.append((restaurant_id, explanation_text))

        if hallucinated:
            logger.warning(
                "Rejected %s hallucinated restaurant_id(s): %s",
                len(hallucinated),
                hallucinated,
            )

        # Empty recommendations from LLM → treat as parse failure so caller can retry /
        # fall back (GQ-13). If we already have zero after stripping hallucinations and
        # the LLM returned a non-empty list of only bad IDs, also fail for retry path.
        if not parsed_rows:
            if not raw_recs:
                raise ResponseParseError("recommendations array is empty")
            raise ResponseParseError(
                "No valid restaurant_id values remained after validation"
            )

        target = min(self._top_k, len(candidates))
        recommendations = self._to_recommendations(
            parsed_rows,
            by_id,
            preferences,
            limit=target,
        )

        backfilled = 0
        if backfill and len(recommendations) < target:
            used_ids = {rec.restaurant.restaurant_id for rec in recommendations}
            used_venues = {rec.restaurant.venue_key() for rec in recommendations}
            fillers = self._rating_sorted(candidates, preferences)
            for restaurant in fillers:
                if len(recommendations) >= target:
                    break
                if restaurant.restaurant_id in used_ids:
                    continue
                venue_key = restaurant.venue_key()
                if venue_key in used_venues:
                    continue
                recommendations.append(
                    Recommendation(
                        restaurant=restaurant,
                        rank=len(recommendations) + 1,
                        explanation=self._default_explanation(preferences),
                    )
                )
                used_ids.add(restaurant.restaurant_id)
                used_venues.add(venue_key)
                backfilled += 1

        summary = data.get("summary")
        summary_text = str(summary).strip() if summary not in (None, "") else None

        meta: dict[str, Any] = {
            "candidates_considered": len(candidates),
            "hallucinated_ids": hallucinated,
            "backfilled_count": backfilled,
            "degraded_mode": False,
            "source": "groq",
        }
        if metadata:
            meta.update(metadata)
            meta.setdefault("degraded_mode", False)
            meta["hallucinated_ids"] = hallucinated
            meta["backfilled_count"] = backfilled

        return RecommendationResponse(
            recommendations=recommendations,
            summary=summary_text,
            metadata=meta,
            message=None,
        )

    def fallback_by_rating(
        self,
        candidates: list[Restaurant],
        preferences: UserPreferences,
        *,
        metadata: dict[str, Any] | None = None,
        message: str | None = None,
    ) -> RecommendationResponse:
        """Build a rating-sorted RecommendationResponse without calling Groq."""
        target = min(self._top_k, len(candidates))
        ranked = self._rating_sorted(candidates, preferences)[:target]
        recommendations = [
            Recommendation(
                restaurant=restaurant,
                rank=index,
                explanation=self._default_explanation(preferences),
            )
            for index, restaurant in enumerate(ranked, start=1)
        ]
        meta: dict[str, Any] = {
            "candidates_considered": len(candidates),
            "degraded_mode": True,
            "source": "rating_fallback",
            "hallucinated_ids": [],
            "backfilled_count": 0,
        }
        if metadata:
            meta.update(metadata)
            meta["degraded_mode"] = True
            meta["source"] = meta.get("source") or "rating_fallback"

        return RecommendationResponse(
            recommendations=recommendations,
            summary=None,
            metadata=meta,
            message=message
            or (
                "AI ranking unavailable — showing top-rated matches "
                "from your filtered candidates."
            ),
        )

    def _load_json(self, content: str) -> Any:
        text = (content or "").strip()
        if not text:
            raise ResponseParseError("Empty LLM response")

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        match = _JSON_FENCE_RE.search(text)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError as exc:
                raise ResponseParseError(f"Invalid JSON in markdown fence: {exc}") from exc

        # Best-effort: first {...} object in the text.
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            snippet = text[start : end + 1]
            try:
                return json.loads(snippet)
            except json.JSONDecodeError as exc:
                raise ResponseParseError(f"Malformed JSON: {exc}") from exc

        raise ResponseParseError("Could not extract JSON object from LLM response")

    def _to_recommendations(
        self,
        rows: list[tuple[str, str]],
        by_id: dict[str, Restaurant],
        preferences: UserPreferences,
        *,
        limit: int,
    ) -> list[Recommendation]:
        recommendations: list[Recommendation] = []
        for restaurant_id, explanation in rows:
            if len(recommendations) >= limit:
                break
            restaurant = by_id[restaurant_id]
            text = explanation or self._default_explanation(preferences)
            recommendations.append(
                Recommendation(
                    restaurant=restaurant,
                    rank=len(recommendations) + 1,
                    explanation=text,
                )
            )
        return recommendations

    def _rating_sorted(
        self,
        candidates: list[Restaurant],
        preferences: UserPreferences | None = None,
    ) -> list[Restaurant]:
        min_rating = float(preferences.min_rating) if preferences is not None else 0.0

        def sort_key(restaurant: Restaurant) -> tuple:
            name = restaurant.name or ""
            if restaurant.rating is None:
                return (1, float("inf"), 0.0, name)
            rating = float(restaurant.rating)
            if min_rating > 0:
                return (0, abs(rating - min_rating), -rating, name)
            return (0, 0.0, -rating, name)

        ranked = sorted(candidates, key=sort_key)
        return self._unique_by_venue(ranked)

    def _unique_by_venue(self, restaurants: list[Restaurant]) -> list[Restaurant]:
        seen: set[str] = set()
        unique: list[Restaurant] = []
        for restaurant in restaurants:
            key = restaurant.venue_key()
            if key in seen:
                continue
            seen.add(key)
            unique.append(restaurant)
        return unique

    def _default_explanation(self, preferences: UserPreferences) -> str:
        cuisine = preferences.cuisine.strip() if preferences.cuisine else "your tastes"
        return (
            f"Matches your preferences for {preferences.location} "
            f"and {cuisine}."
        )
