"""Dataset normalization and preprocessing for the Zomato Hugging Face dataset."""

from __future__ import annotations

import re
from typing import Any

import pandas as pd

# Budget bands from architecture.md §4.3
BUDGET_LOW_MAX = 500
BUDGET_MEDIUM_MAX = 1500

REQUIRED_OUTPUT_COLUMNS = [
    "restaurant_id",
    "name",
    "location",
    "cuisine",
    "rating",
    "cost_for_two",
    "budget_band",
]

# Map common source column names (after snake_case) to canonical fields.
COLUMN_ALIASES: dict[str, str] = {
    "name": "name",
    "location": "location",
    "cuisines": "cuisine",
    "cuisine": "cuisine",
    "rate": "rating",
    "rating": "rating",
    "approx_cost_for_two_people": "cost_for_two",
    "approx_cost_for_two": "cost_for_two",
    "cost_for_two": "cost_for_two",
    "listed_in_city": "listed_in_city",
    "restaurant_id": "restaurant_id",
    "id": "restaurant_id",
}


def to_snake_case(name: str) -> str:
    """Convert a column name to snake_case."""
    cleaned = str(name).strip().lower()
    cleaned = cleaned.replace("%", "pct")
    cleaned = re.sub(r"[^\w\s]", " ", cleaned)
    cleaned = re.sub(r"\s+", "_", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned)
    return cleaned.strip("_")


def normalize_column_names(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with snake_case column names."""
    out = df.copy()
    out.columns = [to_snake_case(col) for col in out.columns]
    return out


def apply_column_aliases(df: pd.DataFrame) -> pd.DataFrame:
    """Rename known source columns to canonical field names."""
    out = df.copy()
    rename_map: dict[str, str] = {}
    for source, target in COLUMN_ALIASES.items():
        if source not in out.columns or source == target:
            continue
        if target not in out.columns:
            rename_map[source] = target
        else:
            # Keep canonical values, but fill gaps from the source alias
            # (e.g. empty `cuisine` alongside a populated `cuisines` column).
            canonical = out[target]
            blank = canonical.isna() | (canonical.astype(str).str.strip() == "")
            out[target] = canonical.where(~blank, out[source])
    if rename_map:
        out = out.rename(columns=rename_map)
    return out


def parse_rating(value: Any) -> float | None:
    """Parse Zomato-style ratings like '4.1/5', 'NEW', '-', or numeric values."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)):
        rating = float(value)
        return rating if 0.0 <= rating <= 5.0 else None

    text = str(value).strip()
    if not text or text.upper() in {"NEW", "-", "NAN", "NONE", "NULL"}:
        return None

    match = re.search(r"(\d+(?:\.\d+)?)", text)
    if not match:
        return None

    rating = float(match.group(1))
    if rating > 5.0 and "/" in text:
        # Unexpected format; ignore
        return None
    if rating > 5.0:
        return None
    return rating


def parse_cost_for_two(value: Any) -> int | None:
    """Parse cost values, stripping currency symbols and commas."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(round(float(value)))

    text = str(value).strip()
    if not text or text in {"-", "--", "nan", "None"}:
        return None

    # Remove currency symbols and grouping commas (e.g. "₹1,200")
    cleaned = re.sub(r"[₹$€£,\s]", "", text)
    match = re.search(r"(\d+(?:\.\d+)?)", cleaned)
    if not match:
        return None
    return int(round(float(match.group(1))))


def assign_budget_band(cost: int | None) -> str | None:
    """Map cost_for_two to low / medium / high budget bands."""
    if cost is None:
        return None
    if cost <= BUDGET_LOW_MAX:
        return "low"
    if cost <= BUDGET_MEDIUM_MAX:
        return "medium"
    return "high"


def normalize_text(value: Any, default: str | None = None) -> str | None:
    """Trim and collapse whitespace; optionally provide a default."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return default
    text = re.sub(r"\s+", " ", str(value)).strip()
    if not text:
        return default
    return text


def generate_restaurant_id(index: int, name: str | None, location: str | None) -> str:
    """Create a stable restaurant_id when the source has none."""
    slug_name = re.sub(r"[^a-z0-9]+", "-", (name or "unknown").lower()).strip("-")
    slug_loc = re.sub(r"[^a-z0-9]+", "-", (location or "unknown").lower()).strip("-")
    return f"r_{index}_{slug_name[:40]}_{slug_loc[:20]}"


def preprocess(df: pd.DataFrame) -> pd.DataFrame:
    """
    Normalize raw Zomato rows into the canonical restaurant schema.

    Output columns include at least:
    restaurant_id, name, location, cuisine, rating, cost_for_two, budget_band
    """
    if df.empty:
        raise ValueError("Dataset is empty; cannot preprocess zero rows.")

    working = normalize_column_names(df)
    working = apply_column_aliases(working)

    missing = [col for col in ("name",) if col not in working.columns]
    if missing:
        raise ValueError(
            f"Missing required source columns after normalization: {missing}. "
            f"Available columns: {list(working.columns)}"
        )

    # Ensure optional source columns exist so vectorized access is safe.
    for col in ("location", "cuisine", "rating", "cost_for_two", "restaurant_id", "listed_in_city"):
        if col not in working.columns:
            working[col] = None

    names = working["name"].map(normalize_text)
    keep = names.notna()
    if not bool(keep.any()):
        raise ValueError("No valid restaurants remained after preprocessing (all rows lacked a name).")

    working = working.loc[keep].copy()
    working["name"] = names.loc[keep].astype(str)

    listed_city = working["listed_in_city"].map(normalize_text)
    location = working["location"].map(normalize_text)
    location = location.where(location.notna(), listed_city).fillna("Unknown")

    cuisine = working["cuisine"].map(lambda value: normalize_text(value, default="Unknown"))
    rating = working["rating"].map(parse_rating)
    cost_for_two = working["cost_for_two"].map(parse_cost_for_two)
    budget_band = cost_for_two.map(assign_budget_band)
    existing_id = working["restaurant_id"].map(normalize_text)
    generated_ids = pd.Series(
        [
            generate_restaurant_id(int(idx) if isinstance(idx, int) else offset, name, loc)
            for offset, (idx, name, loc) in enumerate(
                zip(working.index.tolist(), working["name"].tolist(), location.tolist())
            )
        ],
        index=working.index,
    )
    restaurant_id = existing_id.fillna(generated_ids)

    result = pd.DataFrame(
        {
            "restaurant_id": restaurant_id.astype(str).values,
            "name": working["name"].values,
            "location": location.values,
            "cuisine": cuisine.values,
            "rating": rating.values,
            "cost_for_two": cost_for_two.values,
            "budget_band": budget_band.values,
            "city": "Bangalore",
            "listed_in_city": listed_city.values,
        }
    )
    result = result.drop_duplicates(subset=["restaurant_id"], keep="first")
    result = dedupe_restaurant_frame(result)
    return result


def venue_identity_series(df: pd.DataFrame) -> pd.Series:
    """Vectorized name+location identity used to collapse duplicate listings."""
    return (
        df["name"].fillna("").astype(str).str.strip().str.lower()
        + "|"
        + df["location"].fillna("").astype(str).str.strip().str.lower()
    )


def dedupe_restaurant_frame(df: pd.DataFrame) -> pd.DataFrame:
    """
    Keep one row per restaurant venue (case-insensitive name + location).

    Zomato lists the same place multiple times (buffet vs dine-out, etc.) with
    different IDs. Prefer the highest rating, then first remaining row.
    """
    if df.empty or "name" not in df.columns or "location" not in df.columns:
        return df.reset_index(drop=True) if not df.empty else df

    out = df.copy()
    out["_identity"] = venue_identity_series(out)
    if "rating" in out.columns:
        out["_rating_sort"] = pd.to_numeric(out["rating"], errors="coerce")
        sort_cols = ["_rating_sort"]
        sort_asc: list[bool] = [False]
        if "name" in out.columns:
            sort_cols.append("name")
            sort_asc.append(True)
        out = out.sort_values(by=sort_cols, ascending=sort_asc, na_position="last")
        out = out.drop(columns=["_rating_sort"])
    out = out.drop_duplicates(subset=["_identity"], keep="first")
    out = out.drop(columns=["_identity"]).reset_index(drop=True)
    return out
