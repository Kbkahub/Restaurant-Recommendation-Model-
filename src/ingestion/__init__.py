"""Dataset ingestion (Phase 1)."""

__all__ = ["load_or_ingest", "main", "preprocess"]


def __getattr__(name: str):
    if name in {"load_or_ingest", "main"}:
        from src.ingestion.loader import load_or_ingest, main

        return {"load_or_ingest": load_or_ingest, "main": main}[name]
    if name == "preprocess":
        from src.ingestion.preprocessor import preprocess

        return preprocess
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
