"""End-to-end recommender pipeline: filter → Groq rank → enrich."""

from __future__ import annotations

import logging
import os
import time
from typing import Any

from src.filtering.filter_service import FilterService
from src.llm.groq_client import GroqAuthError, GroqClient, GroqClientError
from src.llm.parser import ResponseParser
from src.llm.prompt_builder import PromptBuilder
from src.models.preferences import UserPreferences
from src.models.recommendation import RecommendationResponse
from src.store.restaurant_store import RestaurantStore

logger = logging.getLogger(__name__)

_LATENCY_WARN_MS = 3000.0


class Recommender:
    """
    Orchestrates filtering and Groq ranking into a RecommendationResponse.

    Inject store / client / services for tests; defaults load from cache + config.
    """

    def __init__(
        self,
        store: RestaurantStore | None = None,
        *,
        filter_service: FilterService | None = None,
        prompt_builder: PromptBuilder | None = None,
        client: GroqClient | None = None,
        parser: ResponseParser | None = None,
        max_candidates: int | None = None,
        top_k: int | None = None,
    ) -> None:
        if max_candidates is None:
            max_candidates = int(os.getenv("MAX_CANDIDATES", "30"))
        if top_k is None:
            top_k = int(os.getenv("TOP_K", "5"))

        self._store = store if store is not None else RestaurantStore()
        self._filter = filter_service or FilterService(
            self._store, max_candidates=max_candidates
        )
        self._prompt_builder = prompt_builder or PromptBuilder(
            max_candidates=max_candidates,
            top_k=top_k,
        )
        # Fail fast on missing/invalid key when a live client is required.
        self._client = client if client is not None else GroqClient()
        self._parser = parser or ResponseParser(top_k=top_k)
        self._top_k = top_k

    @property
    def store(self) -> RestaurantStore:
        return self._store

    def recommend(self, preferences: UserPreferences) -> RecommendationResponse:
        """Run the full pipeline for the given preferences."""
        started = time.perf_counter()
        try:
            return self._recommend(preferences, pipeline_started=started)
        except GroqAuthError:
            raise
        except Exception as exc:
            logger.exception("Unhandled recommender error: %s", exc)
            return RecommendationResponse(
                recommendations=[],
                summary=None,
                metadata={
                    "error": type(exc).__name__,
                    "degraded_mode": False,
                    "candidates_considered": 0,
                },
                message=(
                    "Something went wrong while generating recommendations. "
                    "Please try again."
                ),
            )

    def _recommend(
        self,
        preferences: UserPreferences,
        *,
        pipeline_started: float,
    ) -> RecommendationResponse:
        # --- Filter ---
        filter_result = self._filter.filter(preferences)
        candidate_count = len(filter_result.candidates)
        logger.info(
            "Filter complete: candidates=%s filters_applied=%s relaxed=%s",
            candidate_count,
            filter_result.metadata.get("filters_applied"),
            filter_result.metadata.get("relaxed_filters"),
        )

        if not filter_result.candidates:
            logger.info("No candidates after filtering; skipping Groq")
            return RecommendationResponse(
                recommendations=[],
                summary=None,
                metadata={
                    **filter_result.metadata,
                    "groq_latency_ms": 0.0,
                    "parse_success": False,
                    "degraded_mode": False,
                    "recommendation_count": 0,
                    "total_latency_ms": _elapsed_ms(pipeline_started),
                },
                message=filter_result.message
                or (
                    "No restaurants matched your preferences. "
                    "Try a different location or lower your rating threshold."
                ),
            )

        # --- Groq rank + parse (includes one strict retry + rating fallback) ---
        groq_started = time.perf_counter()
        try:
            ranked = self._parser.rank(
                preferences,
                filter_result.candidates,
                client=self._client,
                prompt_builder=self._prompt_builder,
            )
        except GroqAuthError:
            raise
        except GroqClientError as exc:
            # Should be rare — parser.rank already falls back on API errors.
            logger.warning("Groq client error escaped rank(); falling back: %s", exc)
            ranked = self._parser.fallback_by_rating(
                filter_result.candidates,
                preferences,
                metadata={"fallback_reason": str(exc), "degraded_mode": True},
            )

        groq_latency_ms = _elapsed_ms(groq_started)
        parse_success = not bool(ranked.metadata.get("degraded_mode"))
        if ranked.metadata.get("source") == "groq":
            parse_success = True
        elif ranked.metadata.get("source") == "rating_fallback":
            parse_success = False

        logger.info(
            "Groq stage complete: latency_ms=%.1f parse_success=%s "
            "degraded_mode=%s groq_attempts=%s",
            groq_latency_ms,
            parse_success,
            ranked.metadata.get("degraded_mode"),
            ranked.metadata.get("groq_attempts"),
        )

        if groq_latency_ms > _LATENCY_WARN_MS:
            logger.warning(
                "Groq stage exceeded %.0fms target (%.1fms)",
                _LATENCY_WARN_MS,
                groq_latency_ms,
            )

        # --- Merge metadata ---
        metadata: dict[str, Any] = {
            **filter_result.metadata,
            **(ranked.metadata or {}),
            "groq_latency_ms": round(groq_latency_ms, 1),
            "parse_success": parse_success,
            "recommendation_count": len(ranked.recommendations),
            "total_latency_ms": round(_elapsed_ms(pipeline_started), 1),
        }

        message = ranked.message or filter_result.message
        response = RecommendationResponse(
            recommendations=ranked.recommendations,
            summary=ranked.summary,
            metadata=metadata,
            message=message,
        )

        logger.info(
            "Recommendation complete: count=%s total_latency_ms=%.1f",
            len(response.recommendations),
            metadata["total_latency_ms"],
        )
        return response


def _elapsed_ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000.0
