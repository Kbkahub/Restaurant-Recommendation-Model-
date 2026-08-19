"""Tests for dataset cache handling."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pandas as pd

from src.ingestion.loader import MIN_PRODUCTION_ROWS, _is_undersized_cache, load_or_ingest


def test_undersized_cache_is_detected():
    tiny = pd.DataFrame({"name": ["A"] * 15})
    full = pd.DataFrame({"name": ["A"] * MIN_PRODUCTION_ROWS})
    assert _is_undersized_cache(tiny) is True
    assert _is_undersized_cache(full) is False


def test_load_or_ingest_does_not_treat_sample_parquet_as_production(tmp_path: Path):
    cache = tmp_path / "restaurants.parquet"
    sample = pd.DataFrame(
        [
            {
                "restaurant_id": "r_1",
                "name": "Trattoria Milano",
                "location": "Indiranagar",
                "cuisine": "Italian",
                "rating": 4.5,
                "cost_for_two": 1200,
                "budget_band": "medium",
            }
        ]
    )
    sample.to_parquet(cache, index=False)

    processed = pd.DataFrame(
        [
            {
                "restaurant_id": f"r_{i}",
                "name": f"Place {i}",
                "location": "Koramangala",
                "cuisine": "Chinese" if i % 2 else "Italian",
                "rating": 3.0 + (i % 20) * 0.1,
                "cost_for_two": 800,
                "budget_band": "medium",
            }
            for i in range(MIN_PRODUCTION_ROWS)
        ]
    )
    raw = pd.DataFrame({"name": ["ignored"]})

    with (
        patch("src.ingestion.loader.download_dataset", return_value=raw) as download,
        patch("src.ingestion.loader.preprocess", return_value=processed) as preprocess,
    ):
        loaded = load_or_ingest(cache_path=cache)

    download.assert_called_once()
    preprocess.assert_called_once()
    assert len(loaded) == MIN_PRODUCTION_ROWS
    assert len(pd.read_parquet(cache)) == MIN_PRODUCTION_ROWS


def test_load_or_ingest_returns_fixture_without_overwriting_cache(tmp_path: Path):
    cache = tmp_path / "restaurants.parquet"
    assert not cache.exists()

    with patch(
        "src.ingestion.loader.download_dataset",
        side_effect=RuntimeError("hf down"),
    ):
        loaded = load_or_ingest(cache_path=cache)

    assert len(loaded) >= 1
    assert "cuisine" in loaded.columns
    assert not cache.exists()
