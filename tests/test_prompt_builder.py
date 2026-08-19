"""Unit tests for PromptBuilder (Phase 3 / Phase 6)."""

import json

import pytest

from src.llm.prompt_builder import STRICT_FORMAT_REMINDER, PromptBuilder
from src.models.preferences import UserPreferences
from src.models.restaurant import Restaurant


@pytest.fixture
def preferences() -> UserPreferences:
    return UserPreferences(
        location="Bangalore",
        budget="medium",
        cuisine="Italian",
        min_rating=4.0,
        additional_preferences="family-friendly",
    )


@pytest.fixture
def candidates() -> list[Restaurant]:
    return [
        Restaurant(
            restaurant_id="r_1",
            name='Trattoria "Milano"',
            location="Indiranagar",
            cuisine="Italian, Pizza",
            rating=4.5,
            cost_for_two=1200,
            budget_band="medium",
        ),
        Restaurant(
            restaurant_id="r_2",
            name="Dragon Bowl",
            location="Koramangala",
            cuisine="Chinese",
            rating=4.0,
            cost_for_two=600,
            budget_band="medium",
        ),
        Restaurant(
            restaurant_id="r_3",
            name="Pasta Place",
            location="BTM",
            cuisine="Italian",
            rating=4.2,
            cost_for_two=900,
            budget_band="medium",
        ),
    ]


def test_system_prompt_requires_json_and_no_hallucination(preferences, candidates):
    builder = PromptBuilder(max_candidates=30, top_k=5)
    system = builder.build_system_prompt()

    assert "ONLY from the provided" in system
    assert "JSON" in system
    assert "invent" in system.lower()


def test_user_prompt_contains_preferences_and_candidates(preferences, candidates):
    builder = PromptBuilder(max_candidates=30, top_k=5)
    user = builder.build_user_prompt(preferences, candidates)

    assert "Bangalore" in user
    assert "medium" in user
    assert "Italian" in user
    assert "4.0" in user
    assert "family-friendly" in user
    assert "r_1" in user
    assert "Trattoria" in user
    assert "cost_for_two" in user
    assert "Return up to 3 restaurants" in user or "Return up to 5 restaurants" in user


def test_candidate_cap_enforced(preferences, candidates):
    builder = PromptBuilder(max_candidates=2, top_k=5)
    user = builder.build_user_prompt(preferences, candidates)

    assert "r_1" in user
    assert "r_2" in user
    assert "r_3" not in user
    assert "Return up to 2 restaurants" in user


def test_quotes_in_restaurant_name_serialized_as_json(preferences, candidates):
    builder = PromptBuilder(max_candidates=30, top_k=5)
    user = builder.build_user_prompt(preferences, candidates)

    # Payload section must be valid JSON (names with quotes escaped).
    start = user.index("Candidates:\n") + len("Candidates:\n")
    end = user.index("\n\nTask:")
    payload = json.loads(user[start:end])
    assert payload[0]["name"] == 'Trattoria "Milano"'


def test_strict_flag_appends_format_reminder(preferences, candidates):
    builder = PromptBuilder(max_candidates=30, top_k=5)
    normal = builder.build_user_prompt(preferences, candidates, strict=False)
    strict = builder.build_user_prompt(preferences, candidates, strict=True)

    assert STRICT_FORMAT_REMINDER not in normal
    assert STRICT_FORMAT_REMINDER in strict


def test_build_messages_roles(preferences, candidates):
    builder = PromptBuilder(max_candidates=30, top_k=3)
    messages = builder.build_messages(preferences, candidates)

    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"
    assert "Bangalore" in messages[1]["content"]


def test_additional_preferences_truncated(preferences, candidates):
    preferences.additional_preferences = "x" * 600
    builder = PromptBuilder(max_candidates=30, top_k=5)
    user = builder.build_user_prompt(preferences, candidates)

    assert "x" * 500 in user
    assert "x" * 600 not in user
    assert "…" in user


def test_invalid_constructor_args():
    with pytest.raises(ValueError):
        PromptBuilder(max_candidates=0, top_k=5)
    with pytest.raises(ValueError):
        PromptBuilder(max_candidates=10, top_k=0)
