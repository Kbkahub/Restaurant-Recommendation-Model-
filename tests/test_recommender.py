"""Integration tests for Recommender with mocked Groq (Phase 4 / 6)."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pandas as pd
import pytest

from src.filtering.filter_service import FilterService
from src.llm.groq_client import GroqClientError
from src.llm.parser import ResponseParser
from src.llm.prompt_builder import PromptBuilder
from src.models.preferences import UserPreferences
from src.orchestration.recommender import Recommender
from src.store.restaurant_store import RestaurantStore


@pytest.fixture
def sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "restaurant_id": "r_1",
                "name": "Trattoria Milano",
                "location": "Indiranagar",
                "cuisine": "Italian, Pizza",
                "rating": 4.5,
                "cost_for_two": 1200,
                "budget_band": "medium",
                "city": "Bangalore",
            },
            {
                "restaurant_id": "r_2",
                "name": "Pasta Place",
                "location": "Koramangala",
                "cuisine": "Italian",
                "rating": 4.2,
                "cost_for_two": 900,
                "budget_band": "medium",
                "city": "Bangalore",
            },
            {
                "restaurant_id": "r_3",
                "name": "Dragon Bowl",
                "location": "Koramangala",
                "cuisine": "Chinese",
                "rating": 4.0,
                "cost_for_two": 600,
                "budget_band": "medium",
                "city": "Bangalore",
            },
            {
                "restaurant_id": "r_4",
                "name": "Delhi Dhaba",
                "location": "Connaught Place",
                "cuisine": "North Indian",
                "rating": 4.1,
                "cost_for_two": 800,
                "budget_band": "medium",
                "city": "Delhi",
            },
        ]
    )


@pytest.fixture
def store(sample_df: pd.DataFrame) -> RestaurantStore:
    return RestaurantStore(dataframe=sample_df)


def _groq_payload(ids: list[str], summary: str = "Top Italian picks") -> str:
    return json.dumps(
        {
            "summary": summary,
            "recommendations": [
                {
                    "restaurant_id": rid,
                    "rank": i,
                    "explanation": f"Fits your preferences — {rid}",
                }
                for i, rid in enumerate(ids, start=1)
            ],
        }
    )


def test_recommend_end_to_end_with_mocked_groq(store: RestaurantStore):
    client = MagicMock()
    client.complete.return_value = _groq_payload(["r_2", "r_1"])

    recommender = Recommender(
        store=store,
        client=client,
        filter_service=FilterService(store, max_candidates=30),
        prompt_builder=PromptBuilder(max_candidates=30, top_k=3),
        parser=ResponseParser(top_k=3),
        max_candidates=30,
        top_k=3,
    )

    prefs = UserPreferences(
        location="Bangalore",
        budget="medium",
        cuisine="Italian",
        min_rating=4.0,
        additional_preferences="family-friendly",
    )
    result = recommender.recommend(prefs)

    assert result.summary == "Top Italian picks"
    assert len(result.recommendations) >= 2
    assert result.recommendations[0].restaurant.restaurant_id == "r_2"
    assert result.recommendations[0].restaurant.name == "Pasta Place"
    assert result.recommendations[0].explanation
    assert result.metadata["candidates_considered"] >= 1
    assert "filters_applied" in result.metadata
    assert "groq_latency_ms" in result.metadata
    assert result.metadata["parse_success"] is True
    assert result.metadata["degraded_mode"] is False
    assert result.metadata["recommendation_count"] == len(result.recommendations)
    client.complete.assert_called()


def test_recommend_no_candidates_skips_groq(store: RestaurantStore):
    client = MagicMock()
    recommender = Recommender(
        store=store,
        client=client,
        top_k=3,
        max_candidates=30,
    )

    prefs = UserPreferences(
        location="Tokyo",
        budget="medium",
        cuisine="Italian",
        min_rating=4.0,
    )
    result = recommender.recommend(prefs)

    assert result.recommendations == []
    assert result.message
    assert result.metadata["candidates_considered"] == 0
    assert result.metadata["recommendation_count"] == 0
    client.complete.assert_not_called()


def test_recommend_groq_failure_uses_rating_fallback(store: RestaurantStore):
    client = MagicMock()
    client.complete.side_effect = GroqClientError("rate limit exceeded")

    recommender = Recommender(
        store=store,
        client=client,
        prompt_builder=PromptBuilder(max_candidates=30, top_k=2),
        parser=ResponseParser(top_k=2),
        top_k=2,
        max_candidates=30,
    )

    prefs = UserPreferences(
        location="Bangalore",
        budget="medium",
        cuisine="Italian",
        min_rating=4.0,
    )
    result = recommender.recommend(prefs)

    assert len(result.recommendations) == 2
    assert result.metadata["degraded_mode"] is True
    assert result.metadata["parse_success"] is False
    assert result.recommendations[0].restaurant.restaurant_id == "r_2"
    assert result.message
    assert "groq_latency_ms" in result.metadata


def test_recommend_includes_filter_relaxation_message(store: RestaurantStore):
    client = MagicMock()
    client.complete.return_value = _groq_payload(["r_1", "r_3"])

    recommender = Recommender(
        store=store,
        client=client,
        parser=ResponseParser(top_k=2),
        top_k=2,
        max_candidates=30,
    )

    # Obscure cuisine forces cuisine relaxation for Bangalore medium budget.
    prefs = UserPreferences(
        location="Bangalore",
        budget="medium",
        cuisine="Martian",
        min_rating=0.0,
    )
    result = recommender.recommend(prefs)

    assert result.recommendations
    assert "cuisine" in (result.metadata.get("relaxed_filters") or [])
