"""Hugging Face dataset loader with retry, cache, and CLI entry point."""

from __future__ import annotations

import argparse
import logging
import os
import time
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

from src.config import PROJECT_ROOT
from src.ingestion.preprocessor import preprocess

logger = logging.getLogger(__name__)

DEFAULT_DATASET_NAME = "ManikaSaini/zomato-restaurant-recommendation"
FALLBACK_DATASET_NAMES = (
    "ManikaSaini/zomato-restaurant-recommendation",
    "dhavalpm/zomato-restaurant-recommendation",
)
DEFAULT_CACHE_PATH = PROJECT_ROOT / "data" / "processed" / "restaurants.parquet"
MAX_DOWNLOAD_ATTEMPTS = 3
INITIAL_BACKOFF_SECONDS = 2.0
# Cap each HF attempt so Railway startup cannot hang forever on a stuck download.
DOWNLOAD_ATTEMPT_TIMEOUT_SECONDS = float(os.getenv("HF_DOWNLOAD_TIMEOUT_SECONDS", "120"))
# Tiny caches are the sample fixture, not the Zomato catalog.
MIN_PRODUCTION_ROWS = 100


def _resolve_dataset_name(dataset_name: str | None = None) -> str:
    if dataset_name:
        return dataset_name
    return os.getenv("HF_DATASET_NAME", DEFAULT_DATASET_NAME)


def _resolve_cache_path(cache_path: Path | str | None = None) -> Path:
    if cache_path is not None:
        path = Path(cache_path)
    else:
        path = Path(os.getenv("DATA_CACHE_PATH", str(DEFAULT_CACHE_PATH)))
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def _is_undersized_cache(df: pd.DataFrame) -> bool:
    """True when the Parquet file is the sample fixture rather than the catalog."""
    return df.empty or len(df) < MIN_PRODUCTION_ROWS


def _load_dataset_frame(name: str) -> pd.DataFrame:
    """Download one Hugging Face dataset id and return it as a DataFrame."""
    from datasets import load_dataset

    dataset = load_dataset(name)
    # Prefer 'train' split; otherwise take the first available split.
    if hasattr(dataset, "keys"):
        split_name = "train" if "train" in dataset else next(iter(dataset.keys()))
        split = dataset[split_name]
    else:
        split = dataset

    frame = split.to_pandas()
    if frame.empty:
        raise ValueError(f"Dataset '{name}' returned zero rows.")
    return frame


def download_dataset(dataset_name: str | None = None) -> pd.DataFrame:
    """
    Download the Zomato dataset from Hugging Face with exponential backoff.

    Raises:
        RuntimeError: if all download attempts fail.
        ValueError: if the downloaded split is empty.
    """
    from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout

    names = [_resolve_dataset_name(dataset_name)]
    for fallback in FALLBACK_DATASET_NAMES:
        if fallback not in names:
            names.append(fallback)

    last_error: Exception | None = None

    for name in names:
        for attempt in range(1, MAX_DOWNLOAD_ATTEMPTS + 1):
            try:
                logger.info(
                    "Downloading dataset %s (attempt %s/%s, timeout=%.0fs)",
                    name,
                    attempt,
                    MAX_DOWNLOAD_ATTEMPTS,
                    DOWNLOAD_ATTEMPT_TIMEOUT_SECONDS,
                )
                with ThreadPoolExecutor(max_workers=1) as pool:
                    future = pool.submit(_load_dataset_frame, name)
                    frame = future.result(timeout=DOWNLOAD_ATTEMPT_TIMEOUT_SECONDS)
                logger.info("Downloaded %s rows and %s columns", len(frame), len(frame.columns))
                return frame
            except FuturesTimeout:
                last_error = TimeoutError(
                    f"Timed out after {DOWNLOAD_ATTEMPT_TIMEOUT_SECONDS:.0f}s downloading '{name}'"
                )
                logger.warning("%s", last_error)
                if attempt == MAX_DOWNLOAD_ATTEMPTS:
                    break
                delay = INITIAL_BACKOFF_SECONDS * (2 ** (attempt - 1))
                logger.warning("Retrying in %.1fs...", delay)
                time.sleep(delay)
            except Exception as exc:  # noqa: BLE001 — retry any download/network failure
                last_error = exc
                if attempt == MAX_DOWNLOAD_ATTEMPTS:
                    logger.warning("Giving up on dataset %s after %s attempts: %s", name, attempt, exc)
                    break
                delay = INITIAL_BACKOFF_SECONDS * (2 ** (attempt - 1))
                logger.warning("Download failed (%s). Retrying in %.1fs...", exc, delay)
                time.sleep(delay)

    raise RuntimeError(
        "Failed to download the Zomato dataset after trying: "
        + ", ".join(names)
    ) from last_error


def save_processed(df: pd.DataFrame, cache_path: Path | str | None = None) -> Path:
    """Persist the processed DataFrame to Parquet. Does not write empty frames."""
    if df.empty:
        raise ValueError("Refusing to write an empty Parquet cache.")

    path = _resolve_cache_path(cache_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    logger.info("Wrote %s restaurants to %s", len(df), path)
    return path


def load_or_ingest(
    *,
    refresh: bool = False,
    dataset_name: str | None = None,
    cache_path: Path | str | None = None,
) -> pd.DataFrame:
    """
    Return processed restaurants from cache, or download + preprocess if needed.

    Args:
        refresh: Force re-download and overwrite the cache.
        dataset_name: Hugging Face dataset id.
        cache_path: Local Parquet path for processed data.
    """
    path = _resolve_cache_path(cache_path)

    if path.exists() and not refresh:
        try:
            cached = pd.read_parquet(path)
            if _is_undersized_cache(cached):
                logger.warning(
                    "Ignoring undersized cache (%s rows at %s); re-ingesting full dataset",
                    len(cached),
                    path,
                )
            else:
                logger.info("Loaded %s restaurants from cache %s", len(cached), path)
                return cached
        except Exception as exc:  # noqa: BLE001 — corrupt cache → re-ingest
            logger.warning("Corrupt or unreadable cache (%s). Re-ingesting...", exc)
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

    try:
        raw = download_dataset(dataset_name)
        processed = preprocess(raw)
        if _is_undersized_cache(processed):
            raise ValueError(
                f"Processed dataset has only {len(processed)} rows; expected the full Zomato catalog."
            )
        save_processed(processed, path)
        return processed
    except Exception as exc:
        fixture = PROJECT_ROOT / "tests" / "fixtures" / "sample_restaurants.json"
        if fixture.is_file():
            logger.warning(
                "Dataset ingest failed (%s). Loading sample fixture from %s "
                "(in-memory only; not written to the production cache)",
                exc,
                fixture,
            )
            sample = pd.read_json(fixture)
            if sample.empty:
                raise
            return sample
        raise


def main(argv: list[str] | None = None) -> int:
    """CLI: `python -m src.ingestion.loader [--refresh]`."""
    load_dotenv(PROJECT_ROOT / ".env")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    parser = argparse.ArgumentParser(description="Ingest Zomato dataset from Hugging Face.")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Force re-download and overwrite the local Parquet cache.",
    )
    parser.add_argument(
        "--dataset",
        default=None,
        help=f"Hugging Face dataset id (default: {DEFAULT_DATASET_NAME})",
    )
    parser.add_argument(
        "--cache-path",
        default=None,
        help=f"Output Parquet path (default: {DEFAULT_CACHE_PATH})",
    )
    args = parser.parse_args(argv)

    df = load_or_ingest(
        refresh=args.refresh,
        dataset_name=args.dataset,
        cache_path=args.cache_path,
    )
    print(f"Ready: {len(df)} restaurants cached.")
    print(f"Columns: {list(df.columns)}")
    print(df.head(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
