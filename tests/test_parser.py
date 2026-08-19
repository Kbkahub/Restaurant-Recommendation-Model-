"""Unit tests for ResponseParser and GroqClient (Phase 3)."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from src.llm.groq_client import GroqAuthError, GroqClient, GroqClientError
from src.llm.parser import ResponseParseError, ResponseParser
from src.llm.prompt_builder import PromptBuilder
from src.models.preferences import UserPreferences
from src.models.restaurant import Restaurant


@pytest.fixture
def preferences() -> UserPreferences:
    return UserPreferences(
        location="Bangalore",
        budget="medium",
        cuisine="Italian",
        min_rating=4.0,
    )


@pytest.fixture
def candidates() -> list[Restaurant]:
    return [
        Restaurant(
            restaurant_id="r_1",
            name="Trattoria Milano",
            location="Indiranagar",
            cuisine="Italian",
            rating=4.5,
            cost_for_two=1200,
            budget_band="medium",
        ),
        Restaurant(
            restaurant_id="r_2",
            name="Pasta Place",
            location="BTM",
            cuisine="Italian",
            rating=4.2,
            cost_for_two=900,
            budget_band="medium",
        ),
        Restaurant(
            restaurant_id="r_3",
            name="Cheap Bites",
            location="BTM",
            cuisine="Italian",
            rating=3.8,
            cost_for_two=400,
            budget_band="low",
        ),
    ]


def _llm_json(
    ids: list[str],
    *,
    summary: str = "Great Italian picks",
    explanations: list[str] | None = None,
) -> str:
    explanations = explanations or [f"Good match {i}" for i in ids]
    return json.dumps(
        {
            "summary": summary,
            "recommendations": [
                {
                    "restaurant_id": restaurant_id,
                    "rank": index,
                    "explanation": explanations[index - 1],
                }
                for index, restaurant_id in enumerate(ids, start=1)
            ],
        }
    )


# --- Parser ---


def test_parse_valid_json(preferences, candidates):
    parser = ResponseParser(top_k=5)
    result = parser.parse(
        _llm_json(["r_2", "r_1"]),
        candidates,
        preferences,
        backfill=False,
    )

    assert result.summary == "Great Italian picks"
    assert len(result.recommendations) == 2
    assert result.recommendations[0].restaurant.restaurant_id == "r_2"
    assert result.recommendations[0].rank == 1
    assert result.recommendations[0].explanation == "Good match r_2"
    assert result.recommendations[0].restaurant.name == "Pasta Place"
    assert result.metadata["degraded_mode"] is False
    assert result.metadata["hallucinated_ids"] == []
    assert result.metadata["backfilled_count"] == 0


def test_parse_strips_hallucinated_ids(preferences, candidates):
    parser = ResponseParser(top_k=5)
    payload = _llm_json(["r_1", "hallucinated_99", "r_2"])
    result = parser.parse(payload, candidates, preferences)

    ids = [r.restaurant.restaurant_id for r in result.recommendations]
    assert "hallucinated_99" not in ids
    assert ids[:2] == ["r_1", "r_2"]
    assert "hallucinated_99" in result.metadata["hallucinated_ids"]


def test_parse_malformed_json_raises(preferences, candidates):
    parser = ResponseParser(top_k=5)
    with pytest.raises(ResponseParseError):
        parser.parse("not json at all", candidates, preferences)


def test_parse_missing_recommendations_key_raises(preferences, candidates):
    parser = ResponseParser(top_k=5)
    with pytest.raises(ResponseParseError, match="recommendations"):
        parser.parse(json.dumps({"summary": "hi"}), candidates, preferences)


def test_parse_extracts_json_from_markdown_fence(preferences, candidates):
    parser = ResponseParser(top_k=5)
    fenced = f"Here you go:\n```json\n{_llm_json(['r_1'])}\n```\n"
    result = parser.parse(fenced, candidates, preferences)
    assert result.recommendations[0].restaurant.restaurant_id == "r_1"


def test_parse_empty_recommendations_raises(preferences, candidates):
    parser = ResponseParser(top_k=5)
    with pytest.raises(ResponseParseError, match="empty"):
        parser.parse(
            json.dumps({"summary": "none", "recommendations": []}),
            candidates,
            preferences,
        )


def test_parse_all_hallucinated_ids_raises(preferences, candidates):
    parser = ResponseParser(top_k=5)
    with pytest.raises(ResponseParseError, match="No valid"):
        parser.parse(_llm_json(["fake_1", "fake_2"]), candidates, preferences)


def test_parse_fills_empty_explanation(preferences, candidates):
    parser = ResponseParser(top_k=5)
    payload = _llm_json(["r_1"], explanations=[""])
    result = parser.parse(payload, candidates, preferences)
    assert "Bangalore" in result.recommendations[0].explanation
    assert "Italian" in result.recommendations[0].explanation


def test_parse_strips_duplicate_venues(preferences):
    candidates = [
        Restaurant(
            restaurant_id="r_vs_1",
            name="Vanilla Sky",
            location="HSR",
            cuisine="Chinese, Continental",
            rating=4.7,
            cost_for_two=1200,
            budget_band="medium",
        ),
        Restaurant(
            restaurant_id="r_vs_2",
            name="Vanilla Sky",
            location="HSR",
            cuisine="Chinese, Continental",
            rating=4.6,
            cost_for_two=1200,
            budget_band="medium",
        ),
        Restaurant(
            restaurant_id="r_flame",
            name="Once Upon A Flame",
            location="HSR",
            cuisine="Steak, BBQ",
            rating=4.5,
            cost_for_two=1200,
            budget_band="medium",
        ),
    ]
    parser = ResponseParser(top_k=5)
    result = parser.parse(
        _llm_json(["r_vs_1", "r_vs_2", "r_flame"]),
        candidates,
        preferences,
        backfill=False,
    )
    names = [rec.restaurant.name for rec in result.recommendations]
    assert names.count("Vanilla Sky") == 1
    assert names == ["Vanilla Sky", "Once Upon A Flame"]
    assert [rec.rank for rec in result.recommendations] == [1, 2]


def test_parse_deduplicates_and_reassigns_ranks(preferences, candidates):
    parser = ResponseParser(top_k=5)
    payload = json.dumps(
        {
            "summary": "dupes",
            "recommendations": [
                {"restaurant_id": "r_1", "rank": 1, "explanation": "first"},
                {"restaurant_id": "r_1", "rank": 2, "explanation": "dup"},
                {"restaurant_id": "r_2", "rank": 3, "explanation": "second"},
            ],
        }
    )
    result = parser.parse(payload, candidates, preferences)
    ids = [r.restaurant.restaurant_id for r in result.recommendations]
    assert ids.count("r_1") == 1
    assert result.recommendations[0].rank == 1
    assert result.recommendations[1].rank == 2


def test_parse_backfills_to_top_k(preferences, candidates):
    parser = ResponseParser(top_k=3)
    result = parser.parse(_llm_json(["r_2"]), candidates, preferences, backfill=True)
    assert len(result.recommendations) == 3
    assert result.recommendations[0].restaurant.restaurant_id == "r_2"
    assert result.metadata["backfilled_count"] == 2


def test_fallback_prefers_ratings_near_minimum(preferences, candidates):
    parser = ResponseParser(top_k=2)
    result = parser.fallback_by_rating(candidates, preferences)

    assert result.metadata["degraded_mode"] is True
    assert len(result.recommendations) == 2
    # min_rating is 4.0, so 4.2 is closer than 4.5
    assert result.recommendations[0].restaurant.restaurant_id == "r_2"
    assert result.recommendations[0].restaurant.rating == 4.2
    assert result.message is not None


def test_rank_retries_on_parse_failure_then_succeeds(preferences, candidates):
    parser = ResponseParser(top_k=2)
    builder = PromptBuilder(max_candidates=30, top_k=2)

    client = MagicMock()
    client.complete.side_effect = [
        "not-json",
        _llm_json(["r_1", "r_2"]),
    ]

    result = parser.rank(
        preferences, candidates, client=client, prompt_builder=builder
    )

    assert len(result.recommendations) == 2
    assert result.metadata["groq_attempts"] == 2
    assert result.metadata["degraded_mode"] is False
    assert client.complete.call_count == 2
    # Second call should use strict prompt.
    second_messages = client.complete.call_args_list[1].args[0]
    assert "IMPORTANT" in second_messages[1]["content"]


def test_rank_falls_back_after_two_parse_failures(preferences, candidates):
    parser = ResponseParser(top_k=2)
    client = MagicMock()
    client.complete.side_effect = ["bad", "also bad"]

    result = parser.rank(preferences, candidates, client=client)

    assert result.metadata["degraded_mode"] is True
    assert result.metadata["source"] == "rating_fallback" or result.metadata[
        "degraded_mode"
    ]
    assert len(result.recommendations) == 2
    assert result.recommendations[0].restaurant.restaurant_id == "r_2"


def test_rank_falls_back_on_api_failure(preferences, candidates):
    parser = ResponseParser(top_k=2)
    client = MagicMock()
    client.complete.side_effect = GroqClientError("rate limit")

    result = parser.rank(preferences, candidates, client=client)

    assert result.metadata["degraded_mode"] is True
    assert client.complete.call_count == 1


def test_rank_empty_candidates(preferences):
    parser = ResponseParser(top_k=5)
    client = MagicMock()
    result = parser.rank(preferences, [], client=client)
    assert result.recommendations == []
    client.complete.assert_not_called()


# --- Groq client ---


def _mock_completion(content: str) -> Any:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def test_groq_client_complete_success():
    sdk = MagicMock()
    sdk.chat.completions.create.return_value = _mock_completion('{"ok": true}')

    client = GroqClient(
        api_key="test-key",
        model="llama-3.1-8b-instant",
        client=sdk,
        max_retries=0,
    )
    content = client.complete(
        [{"role": "system", "content": "sys"}, {"role": "user", "content": "usr"}]
    )

    assert content == '{"ok": true}'
    kwargs = sdk.chat.completions.create.call_args.kwargs
    assert kwargs["temperature"] == 0.3
    assert kwargs["response_format"] == {"type": "json_object"}
    assert kwargs["model"] == "llama-3.1-8b-instant"


def test_groq_client_retries_on_rate_limit(monkeypatch):
    sdk = MagicMock()

    class FakeRateLimit(Exception):
        pass

    # Patch the names used inside groq_client module.
    import src.llm.groq_client as groq_mod

    monkeypatch.setattr(groq_mod, "RateLimitError", FakeRateLimit)

    sdk.chat.completions.create.side_effect = [
        FakeRateLimit("slow down"),
        _mock_completion('{"ok": true}'),
    ]

    sleeps: list[float] = []
    monkeypatch.setattr(groq_mod.time, "sleep", lambda s: sleeps.append(s))

    client = GroqClient(
        api_key="test-key",
        model="llama-3.1-8b-instant",
        client=sdk,
        max_retries=1,
        backoff_base_seconds=0.5,
    )
    content = client.complete([{"role": "user", "content": "hi"}])

    assert content == '{"ok": true}'
    assert sdk.chat.completions.create.call_count == 2
    assert sleeps == [0.5]


def test_groq_client_auth_error_no_retry(monkeypatch):
    import src.llm.groq_client as groq_mod

    class FakeAuth(Exception):
        pass

    monkeypatch.setattr(groq_mod, "AuthenticationError", FakeAuth)
    sdk = MagicMock()
    sdk.chat.completions.create.side_effect = FakeAuth("bad key")

    client = GroqClient(
        api_key="bad",
        model="llama-3.1-8b-instant",
        client=sdk,
        max_retries=1,
    )
    with pytest.raises(GroqAuthError):
        client.complete([{"role": "user", "content": "hi"}])
    assert sdk.chat.completions.create.call_count == 1


def test_groq_client_empty_api_key_raises():
    with pytest.raises(GroqAuthError):
        GroqClient(api_key="  ", model="llama-3.1-8b-instant", client=MagicMock())
