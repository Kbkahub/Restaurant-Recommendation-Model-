"""Unit tests for dataset preprocessing (Phase 1)."""

import pandas as pd
import pytest

from src.ingestion.preprocessor import (
    assign_budget_band,
    parse_cost_for_two,
    parse_rating,
    preprocess,
    to_snake_case,
)


def test_to_snake_case_handles_special_columns():
    assert to_snake_case("approx_cost(for two people)") == "approx_cost_for_two_people"
    assert to_snake_case("listed_in(city)") == "listed_in_city"
    assert to_snake_case("Rate") == "rate"


def test_parse_rating_common_formats():
    assert parse_rating("4.1/5") == 4.1
    assert parse_rating("3.9 /5 ") == 3.9
    assert parse_rating(4.5) == 4.5
    assert parse_rating("NEW") is None
    assert parse_rating("-") is None
    assert parse_rating(None) is None
    assert parse_rating("12.0") is None


def test_parse_cost_for_two():
    assert parse_cost_for_two("₹1,200") == 1200
    assert parse_cost_for_two("800") == 800
    assert parse_cost_for_two(500) == 500
    assert parse_cost_for_two("--") is None
    assert parse_cost_for_two(None) is None


@pytest.mark.parametrize(
    ("cost", "expected"),
    [
        (500, "low"),
        (501, "medium"),
        (1500, "medium"),
        (1501, "high"),
        (None, None),
    ],
)
def test_assign_budget_band_boundaries(cost, expected):
    assert assign_budget_band(cost) == expected


def test_preprocess_maps_zomato_columns_and_generates_ids():
    raw = pd.DataFrame(
        [
            {
                "name": "  Jalsa  ",
                "location": "Banashankari",
                "cuisines": "North Indian, Mughlai",
                "rate": "4.1/5",
                "approx_cost(for two people)": "800",
                "listed_in(city)": "Banashankari",
            },
            {
                "name": "Cafe Coffee Day",
                "location": "Banashankari",
                "cuisines": "Cafe",
                "rate": "NEW",
                "approx_cost(for two people)": "₹400",
                "listed_in(city)": "Banashankari",
            },
            {
                "name": "   ",  # dropped — empty name
                "location": "BTM",
                "cuisines": "Chinese",
                "rate": "3.5/5",
                "approx_cost(for two people)": "2000",
                "listed_in(city)": "BTM",
            },
        ]
    )

    result = preprocess(raw)

    assert len(result) == 2
    for col in ("restaurant_id", "name", "location", "cuisine", "rating", "cost_for_two", "budget_band"):
        assert col in result.columns

    first = result.iloc[0]
    assert first["name"] == "Jalsa"
    assert first["location"] == "Banashankari"
    assert first["cuisine"] == "North Indian, Mughlai"
    assert first["rating"] == 4.1
    assert first["cost_for_two"] == 800
    assert first["budget_band"] == "medium"
    assert str(first["restaurant_id"]).startswith("r_")

    second = result.iloc[1]
    assert pd.isna(second["rating"])
    assert second["cost_for_two"] == 400
    assert second["budget_band"] == "low"


def test_preprocess_dedupes_same_name_and_location():
    raw = pd.DataFrame(
        [
            {
                "name": "Vanilla Sky",
                "location": "HSR",
                "cuisines": "Chinese, Continental",
                "rate": "4.6/5",
                "approx_cost(for two people)": "1200",
                "listed_in(city)": "HSR",
            },
            {
                "name": "Vanilla Sky",
                "location": "HSR",
                "cuisines": "Chinese, Continental, North Indian",
                "rate": "4.7/5",
                "approx_cost(for two people)": "1200",
                "listed_in(city)": "HSR",
            },
            {
                "name": "Once Upon A Flame",
                "location": "HSR",
                "cuisines": "Steak, BBQ",
                "rate": "4.5/5",
                "approx_cost(for two people)": "1200",
                "listed_in(city)": "HSR",
            },
        ]
    )
    result = preprocess(raw)
    names = result["name"].tolist()
    assert names.count("Vanilla Sky") == 1
    vanilla = result.loc[result["name"] == "Vanilla Sky"].iloc[0]
    assert vanilla["rating"] == 4.7
    assert len(result) == 2


def test_preprocess_empty_raises():
    with pytest.raises(ValueError, match="empty"):
        preprocess(pd.DataFrame())


def test_restaurant_store_with_dataframe():
    from src.store.restaurant_store import RestaurantStore

    df = pd.DataFrame(
        [
            {
                "restaurant_id": "r_1",
                "name": "Trattoria",
                "location": "Indiranagar",
                "cuisine": "Italian, Pizza",
                "rating": 4.5,
                "cost_for_two": 1200,
                "budget_band": "medium",
            },
            {
                "restaurant_id": "r_2",
                "name": "Dragon Bowl",
                "location": "Koramangala",
                "cuisine": "Chinese",
                "rating": 4.0,
                "cost_for_two": 600,
                "budget_band": "medium",
            },
        ]
    )
    store = RestaurantStore(dataframe=df)

    assert len(store) == 2
    assert len(store.get_all()) == 2
    assert store.get_by_id("r_1")["name"] == "Trattoria"
    assert store.get_by_id("missing") is None
    assert store.get_locations() == ["Indiranagar", "Koramangala"]
    assert "Italian" in store.get_cuisines()
    assert "Pizza" in store.get_cuisines()
    assert "Chinese" in store.get_cuisines()
