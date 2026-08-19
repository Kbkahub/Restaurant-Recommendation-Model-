"""In-memory restaurant store backed by the processed Parquet cache."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import PROJECT_ROOT
from src.ingestion.loader import load_or_ingest
from src.ingestion.preprocessor import dedupe_restaurant_frame

logger = logging.getLogger(__name__)

DEFAULT_CACHE_PATH = PROJECT_ROOT / "data" / "processed" / "restaurants.parquet"


class RestaurantStore:
    """Query interface over normalized restaurant records."""

    def __init__(
        self,
        cache_path: Path | str | None = None,
        *,
        refresh: bool = False,
        dataframe: pd.DataFrame | None = None,
    ) -> None:
        """
        Load restaurants from Parquet cache (ingesting if needed).

        Args:
            cache_path: Path to processed Parquet file.
            refresh: Force re-download from Hugging Face.
            dataframe: Optional pre-built DataFrame (skips disk/HF load; useful in tests).
        """
        if dataframe is not None:
            self._df = dataframe.copy()
        else:
            self._df = load_or_ingest(refresh=refresh, cache_path=cache_path or DEFAULT_CACHE_PATH)

        self._df = dedupe_restaurant_frame(self._df)
        self._validate_schema()
        self._by_id = {
            str(row["restaurant_id"]): row.to_dict()
            for _, row in self._df.iterrows()
        }
        logger.info("RestaurantStore ready with %s restaurants", len(self._df))

    def _validate_schema(self) -> None:
        required = {"restaurant_id", "name", "location", "cuisine", "rating", "cost_for_two"}
        missing = required - set(self._df.columns)
        if missing:
            raise ValueError(f"Restaurant store missing required columns: {sorted(missing)}")
        if self._df.empty:
            raise ValueError("Restaurant store is empty.")

    def get_all(self) -> list[dict[str, Any]]:
        """Return all restaurant records as dictionaries."""
        return self._df.to_dict(orient="records")

    def get_by_id(self, restaurant_id: str) -> dict[str, Any] | None:
        """Return a single restaurant by id, or None if not found."""
        return self._by_id.get(str(restaurant_id))

    def get_locations(self) -> list[str]:
        """Return sorted unique location values."""
        values = (
            self._df["location"]
            .dropna()
            .astype(str)
            .str.strip()
            .loc[lambda s: s != ""]
            .unique()
            .tolist()
        )
        return sorted(values, key=str.lower)

    def get_cuisines(self) -> list[str]:
        """
        Return sorted unique cuisine tokens.

        Multi-cuisine strings like 'Italian, Chinese' are split on commas.
        """
        tokens: set[str] = set()
        for value in self._df["cuisine"].dropna().astype(str):
            for part in value.split(","):
                token = part.strip()
                if token and token.lower() != "unknown":
                    tokens.add(token)
        return sorted(tokens, key=str.lower)

    def to_dataframe(self) -> pd.DataFrame:
        """Return a copy of the underlying DataFrame."""
        return self._df.copy()

    def __len__(self) -> int:
        return len(self._df)
