"""Unit tests for FilterService and domain models (Phase 2)."""

import pandas as pd
import pytest
from pydantic import ValidationError

from src.filtering.filter_service import FilterService
from src.models.preferences import UserPreferences
from src.models.restaurant import Restaurant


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
                "name": "Dragon Bowl",
                "location": "Koramangala",
                "cuisine": "Chinese",
                "rating": 4.0,
                "cost_for_two": 600,
                "budget_band": "medium",
                "city": "Bangalore",
            },
            {
                "restaurant_id": "r_3",
                "name": "Budget Bites",
                "location": "BTM",
                "cuisine": "North Indian",
                "rating": 3.2,
                "cost_for_two": 300,
                "budget_band": "low",
                "city": "Bangalore",
            },
            {
                "restaurant_id": "r_4",
                "name": "Luxury Italian",
                "location": "Indiranagar",
                "cuisine": "Italian",
                "rating": 4.8,
                "cost_for_two": 2500,
                "budget_band": "high",
                "city": "Bangalore",
            },
            {
                "restaurant_id": "r_5",
                "name": "Delhi Dhaba",
                "location": "Connaught Place",
                "cuisine": "North Indian",
                "rating": 4.1,
                "cost_for_two": 800,
                "budget_band": "medium",
                "city": "Delhi",
            },
            {
                "restaurant_id": "r_6",
                "name": "No Rating Cafe",
                "location": "Indiranagar",
                "cuisine": "Cafe",
                "rating": None,
                "cost_for_two": 400,
                "budget_band": "low",
                "city": "Bangalore",
            },
        ]
    )


def test_user_preferences_validation():
    prefs = UserPreferences(
        location="  Bangalore ",
        budget="Medium",
        cuisine="Italian",
        min_rating=4.0,
    )
    assert prefs.location == "Bangalore"
    assert prefs.budget == "medium"


def test_user_preferences_rejects_invalid_rating():
    with pytest.raises(ValidationError):
        UserPreferences(location="Bangalore", budget="low", min_rating=6.0)


def test_user_preferences_caps_additional_preferences():
    prefs = UserPreferences(
        location="Bangalore",
        budget="low",
        additional_preferences="y" * 600,
    )
    assert prefs.additional_preferences is not None
    assert len(prefs.additional_preferences) == 500
    assert prefs.additional_preferences_truncated is True


def test_filter_by_location_cuisine_budget_rating(sample_df):
    service = FilterService(sample_df, max_candidates=30)
    prefs = UserPreferences(
        location="Bangalore",
        budget="medium",
        cuisine="Italian",
        min_rating=4.0,
    )
    result = service.filter(prefs)

    assert 0 < len(result.candidates) <= 30
    assert all(isinstance(r, Restaurant) for r in result.candidates)
    ids = {r.restaurant_id for r in result.candidates}
    assert "r_1" in ids
    assert "r_4" not in ids  # high budget
    assert result.metadata["relaxed_filters"] == []
    assert "location" in result.metadata["filters_applied"]
    assert "cuisine" in result.metadata["filters_applied"]


def test_location_alias_bengaluru(sample_df):
    service = FilterService(sample_df, max_candidates=30)
    prefs = UserPreferences(location="Bengaluru", budget="medium", cuisine="", min_rating=0)
    result = service.filter(prefs)
    assert any(r.city == "Bangalore" for r in result.candidates)


def test_empty_cuisine_means_any(sample_df):
    service = FilterService(sample_df, max_candidates=30)
    prefs = UserPreferences(location="Bangalore", budget="medium", cuisine="", min_rating=4.0)
    result = service.filter(prefs)
    assert "cuisine" not in result.metadata["filters_applied"]
    assert len(result.candidates) >= 1


def test_cuisine_fallback_relaxation(sample_df):
    service = FilterService(sample_df, max_candidates=30)
    prefs = UserPreferences(
        location="Bangalore",
        budget="medium",
        cuisine="Itallian",  # typo — no exact match
        min_rating=4.0,
    )
    result = service.filter(prefs)
    assert "cuisine" in result.metadata["relaxed_filters"]
    assert len(result.candidates) >= 1
    assert result.message is not None


def test_known_cuisine_is_not_relaxed_when_missing_locally(sample_df):
    service = FilterService(sample_df, max_candidates=30)
    prefs = UserPreferences(
        location="Indiranagar",
        budget="medium",
        cuisine="Chinese",
        min_rating=0,
    )
    result = service.filter(prefs)
    assert result.candidates == []
    assert "cuisine" in result.metadata["filters_applied"]
    assert "cuisine" not in result.metadata["relaxed_filters"]


def test_min_rating_is_not_relaxed(sample_df):
    service = FilterService(sample_df, max_candidates=30)
    prefs = UserPreferences(
        location="Koramangala",
        budget="medium",
        cuisine="",
        min_rating=4.5,
    )
    result = service.filter(prefs)
    assert result.candidates == []
    assert "rating" in result.metadata["filters_applied"]
    assert "rating" not in result.metadata["relaxed_filters"]
    ids = {r.restaurant_id for r in result.candidates}
    assert "r_2" not in ids  # Dragon Bowl 4.0


def test_changing_cuisine_changes_candidates(sample_df):
    service = FilterService(sample_df, max_candidates=30)
    italian = service.filter(
        UserPreferences(location="Bangalore", budget="medium", cuisine="Italian", min_rating=0)
    )
    chinese = service.filter(
        UserPreferences(location="Bangalore", budget="medium", cuisine="Chinese", min_rating=0)
    )
    assert {r.restaurant_id for r in italian.candidates} == {"r_1"}
    assert {r.restaurant_id for r in chinese.candidates} == {"r_2"}


def test_raising_min_rating_excludes_lower_rated(sample_df):
    service = FilterService(sample_df, max_candidates=30)
    loose = service.filter(
        UserPreferences(location="Bangalore", budget="medium", cuisine="", min_rating=3.5)
    )
    tight = service.filter(
        UserPreferences(location="Bangalore", budget="medium", cuisine="", min_rating=4.1)
    )
    loose_ids = {r.restaurant_id for r in loose.candidates}
    tight_ids = {r.restaurant_id for r in tight.candidates}
    assert "r_1" in loose_ids and "r_2" in loose_ids
    assert tight_ids == {"r_1"}


def test_lower_min_rating_surfaces_lower_rated_restaurants():
    rows = []
    for i, rating in enumerate([3.5, 3.6, 3.7, 4.5, 4.7, 4.9]):
        rows.append(
            {
                "restaurant_id": f"r_band_{i}",
                "name": f"Place {rating}",
                "location": "Indiranagar",
                "cuisine": "Italian",
                "rating": rating,
                "cost_for_two": 1000,
                "budget_band": "medium",
                "city": "Bangalore",
            }
        )
    df = pd.DataFrame(rows)
    service = FilterService(df, max_candidates=3)
    result = service.filter(
        UserPreferences(location="Indiranagar", budget="medium", cuisine="Italian", min_rating=3.5)
    )
    ratings = [r.rating for r in result.candidates]
    assert ratings
    assert max(ratings) <= 4.0
    assert min(ratings) >= 3.5
    high = service.filter(
        UserPreferences(location="Indiranagar", budget="medium", cuisine="Italian", min_rating=4.5)
    )
    high_ratings = [r.rating for r in high.candidates]
    assert high_ratings
    assert min(high_ratings) >= 4.5
    assert {r.restaurant_id for r in result.candidates}.isdisjoint({r.restaurant_id for r in high.candidates})


def test_unknown_location_returns_empty_with_message(sample_df):
    service = FilterService(sample_df, max_candidates=30)
    prefs = UserPreferences(location="Tokyo", budget="medium", cuisine="Italian", min_rating=4.0)
    result = service.filter(prefs)
    assert result.candidates == []
    assert result.metadata["candidates_considered"] == 0
    assert result.message is not None
    assert "No restaurants matched" in result.message


def test_max_candidates_cap(sample_df):
    # Duplicate Bangalore medium rows by reusing frame enlarged
    rows = []
    for i in range(40):
        rows.append(
            {
                "restaurant_id": f"r_extra_{i}",
                "name": f"Place {i}",
                "location": "Indiranagar",
                "cuisine": "Italian",
                "rating": 4.0 + (i % 10) * 0.01,
                "cost_for_two": 1000,
                "budget_band": "medium",
                "city": "Bangalore",
            }
        )
    df = pd.concat([sample_df, pd.DataFrame(rows)], ignore_index=True)
    service = FilterService(df, max_candidates=5)
    prefs = UserPreferences(location="Bangalore", budget="medium", cuisine="Italian", min_rating=0)
    result = service.filter(prefs)
    assert len(result.candidates) <= 5
    # Sorted by rating descending
    ratings = [r.rating if r.rating is not None else -1 for r in result.candidates]
    assert ratings == sorted(ratings, reverse=True)


def test_rating_excludes_nan_when_min_set(sample_df):
    service = FilterService(sample_df, max_candidates=30)
    prefs = UserPreferences(location="Indiranagar", budget="low", cuisine="", min_rating=1.0)
    result = service.filter(prefs)
    ids = {r.restaurant_id for r in result.candidates}
    assert "r_6" not in ids  # null rating


def test_additional_preferences_in_metadata_only(sample_df):
    service = FilterService(sample_df, max_candidates=30)
    prefs = UserPreferences(
        location="Bangalore",
        budget="medium",
        cuisine="Italian",
        min_rating=4.0,
        additional_preferences="family-friendly, outdoor seating",
    )
    result = service.filter(prefs)
    assert result.metadata["additional_preferences"] == "family-friendly, outdoor seating"


def test_deduplicates_same_name_and_location(sample_df):
    extra = pd.DataFrame(
        [
            {
                "restaurant_id": "r_1b",
                "name": "Trattoria Milano",
                "location": "Indiranagar",
                "cuisine": "Italian, Pizza",
                "rating": 4.4,
                "cost_for_two": 1200,
                "budget_band": "medium",
                "city": "Bangalore",
            }
        ]
    )
    df = pd.concat([sample_df, extra], ignore_index=True)
    service = FilterService(df, max_candidates=30)
    prefs = UserPreferences(
        location="Indiranagar",
        budget="medium",
        cuisine="Italian",
        min_rating=0,
    )
    result = service.filter(prefs)
    names = [r.name for r in result.candidates]
    assert names.count("Trattoria Milano") == 1
    trattoria = next(r for r in result.candidates if r.name == "Trattoria Milano")
    assert trattoria.restaurant_id == "r_1"
    assert trattoria.rating == 4.5


def test_deduplicates_by_restaurant_id(sample_df):
    dup = pd.concat([sample_df, sample_df.iloc[[0]]], ignore_index=True)
    service = FilterService(dup, max_candidates=30)
    prefs = UserPreferences(location="Indiranagar", budget="medium", cuisine="Italian", min_rating=0)
    result = service.filter(prefs)
    ids = [r.restaurant_id for r in result.candidates]
    assert ids.count("r_1") == 1
