"""Groq API client wrapper with timeout/rate-limit retry."""

from __future__ import annotations

import logging
import time
from typing import Any

from groq import Groq

logger = logging.getLogger(__name__)

# Optional imports — older/newer SDK versions may differ slightly.
try:
    from groq import APIConnectionError, APIStatusError, APITimeoutError, RateLimitError
except ImportError:  # pragma: no cover - defensive for SDK variants
    APIConnectionError = type("APIConnectionError", (Exception,), {})  # type: ignore[misc,assignment]
    APIStatusError = type("APIStatusError", (Exception,), {})  # type: ignore[misc,assignment]
    APITimeoutError = type("APITimeoutError", (Exception,), {})  # type: ignore[misc,assignment]
    RateLimitError = type("RateLimitError", (Exception,), {})  # type: ignore[misc,assignment]

try:
    from groq import AuthenticationError
except ImportError:  # pragma: no cover
    AuthenticationError = type("AuthenticationError", (Exception,), {})  # type: ignore[misc,assignment]


class GroqClientError(Exception):
    """Base error for Groq client failures after retries are exhausted."""


class GroqAuthError(GroqClientError):
    """Raised when the API key is rejected."""


class GroqModelError(GroqClientError):
    """Raised when the configured model is invalid or unavailable."""


class GroqClient:
    """Thin wrapper around the official Groq chat completions API."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 30.0,
        max_retries: int = 1,
        backoff_base_seconds: float = 1.0,
        client: Any | None = None,
    ) -> None:
        if api_key is None or model is None:
            from src.config import get_settings

            settings = get_settings()
            api_key = api_key or settings.groq_api_key
            model = model or settings.groq_model

        if not api_key or not str(api_key).strip():
            raise GroqAuthError(
                "GROQ_API_KEY is missing or empty. "
                "Copy .env.example to .env and set your key from "
                "https://console.groq.com/keys"
            )

        self._model = model
        self._timeout = timeout
        self._max_retries = max(0, max_retries)
        self._backoff_base_seconds = backoff_base_seconds
        self._client = client or Groq(api_key=api_key, timeout=timeout)

    @property
    def model(self) -> str:
        return self._model

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.3,
        use_json_response_format: bool = True,
    ) -> str:
        """
        Call chat completions and return the assistant message content.

        Retries once (by default) on timeout, connection, and rate-limit errors
        with exponential backoff. Auth and model errors fail immediately.
        """
        last_error: Exception | None = None
        attempts = self._max_retries + 1

        for attempt in range(attempts):
            try:
                return self._create_completion(
                    messages,
                    temperature=temperature,
                    use_json_response_format=use_json_response_format,
                )
            except GroqAuthError:
                raise
            except GroqModelError:
                raise
            except GroqClientError as exc:
                last_error = exc
                if attempt >= attempts - 1:
                    break
                delay = self._backoff_base_seconds * (2**attempt)
                logger.warning(
                    "Groq call failed (attempt %s/%s): %s; retrying in %.1fs",
                    attempt + 1,
                    attempts,
                    exc,
                    delay,
                )
                time.sleep(delay)

        assert last_error is not None
        raise last_error

    def _create_completion(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        use_json_response_format: bool,
    ) -> str:
        kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "temperature": temperature,
        }
        if use_json_response_format:
            kwargs["response_format"] = {"type": "json_object"}

        try:
            response = self._client.chat.completions.create(**kwargs)
        except AuthenticationError as exc:
            raise GroqAuthError(
                "GROQ_API_KEY was rejected by Groq. Check your key at "
                "https://console.groq.com/keys"
            ) from exc
        except RateLimitError as exc:
            raise GroqClientError(f"Groq rate limit exceeded: {exc}") from exc
        except APITimeoutError as exc:
            raise GroqClientError(f"Groq request timed out: {exc}") from exc
        except APIConnectionError as exc:
            raise GroqClientError(f"Groq connection error: {exc}") from exc
        except APIStatusError as exc:
            status = getattr(exc, "status_code", None)
            message = str(exc)
            if status in {400, 404} and "model" in message.lower():
                raise GroqModelError(
                    f"Invalid or unavailable Groq model '{self._model}'. "
                    "Set GROQ_MODEL to a valid ID such as "
                    "openai/gpt-oss-120b or openai/gpt-oss-20b "
                    "(see https://console.groq.com/docs/models)."
                ) from exc
            # GQ-16: some models may reject response_format — retry once without it.
            if (
                use_json_response_format
                and status == 400
                and "response_format" in message.lower()
            ):
                logger.warning(
                    "Model rejected response_format=json_object; retrying without it"
                )
                return self._create_completion(
                    messages,
                    temperature=temperature,
                    use_json_response_format=False,
                )
            raise GroqClientError(f"Groq API error ({status}): {exc}") from exc
        except Exception as exc:  # pragma: no cover - unexpected SDK errors
            name = type(exc).__name__.lower()
            if "ratelimit" in name or "timeout" in name or "connection" in name:
                raise GroqClientError(f"Groq transient error: {exc}") from exc
            raise GroqClientError(f"Groq request failed: {exc}") from exc

        try:
            content = response.choices[0].message.content
        except (AttributeError, IndexError, TypeError) as exc:
            raise GroqClientError("Groq returned an empty or malformed response") from exc

        if content is None or not str(content).strip():
            raise GroqClientError("Groq returned an empty message body")

        return str(content)
