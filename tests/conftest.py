"""Shared pytest fixtures."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from src.store.restaurant_store import RestaurantStore

FIXTURES_DIR = Path(__file__).parent / "fixtures"
SAMPLE_RESTAURANTS_PATH = FIXTURES_DIR / "sample_restaurants.json"


def load_sample_restaurants() -> list[dict]:
    return json.loads(SAMPLE_RESTAURANTS_PATH.read_text(encoding="utf-8"))


@pytest.fixture
def sample_restaurants() -> list[dict]:
    return load_sample_restaurants()


@pytest.fixture
def sample_restaurants_df(sample_restaurants: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(sample_restaurants)


@pytest.fixture
def sample_store(sample_restaurants_df: pd.DataFrame) -> RestaurantStore:
    return RestaurantStore(dataframe=sample_restaurants_df)
