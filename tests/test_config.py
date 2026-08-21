"""Tests for application configuration."""

import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.config import PROJECT_ROOT, Settings, get_settings


@pytest.fixture(autouse=True)
def clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_settings_loads_from_env(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key-123")
    monkeypatch.setenv("GROQ_MODEL", "llama-3.1-8b-instant")
    monkeypatch.setenv("MAX_CANDIDATES", "20")
    monkeypatch.setenv("TOP_K", "3")

    loaded = Settings()

    assert loaded.groq_api_key == "test-key-123"
    assert loaded.groq_model == "llama-3.1-8b-instant"
    assert loaded.max_candidates == 20
    assert loaded.top_k == 3


def test_missing_groq_api_key_raises_clear_error(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "")

    with pytest.raises(ValidationError) as exc_info:
        Settings()

    message = str(exc_info.value)
    assert "GROQ_API_KEY" in message
    assert "console.groq.com" in message


def test_empty_groq_api_key_raises_clear_error(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "   ")

    with pytest.raises(ValidationError) as exc_info:
        Settings()

    message = str(exc_info.value)
    assert "GROQ_API_KEY" in message
    assert "console.groq.com" in message


def test_top_k_clamped_to_max_candidates(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("MAX_CANDIDATES", "5")
    monkeypatch.setenv("TOP_K", "10")

    loaded = Settings()

    assert loaded.max_candidates == 5
    assert loaded.top_k == 5


def test_resolved_data_cache_path(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("DATA_CACHE_PATH", "data/processed/restaurants.parquet")

    loaded = Settings()

    assert loaded.resolved_data_cache_path() == PROJECT_ROOT / "data/processed/restaurants.parquet"


def test_get_settings_cached(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    first = get_settings()
    second = get_settings()

    assert first is second


def test_cors_origins_parsed(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173, https://example.com")

    loaded = Settings()

    assert loaded.cors_origin_list() == [
        "http://localhost:5173",
        "https://example.com",
    ]
    assert loaded.cors_origin_regex() is None


def test_cors_wildcard_origins_become_regex(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://app.vercel.app,https://*.vercel.app,https://preview-*.vercel.app",
    )

    loaded = Settings()

    assert loaded.cors_origin_list() == ["https://app.vercel.app"]
    regex = loaded.cors_origin_regex()
    assert regex is not None
    assert re.search(regex, "https://foo.vercel.app")
    assert re.search(regex, "https://preview-abc.vercel.app")
    assert not re.search(regex, "https://evil.example.com")
