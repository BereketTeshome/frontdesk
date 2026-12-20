"""Gemini provider, talking to the Generative Language REST API.

Used because its free tier needs no credit card. Hits the REST endpoint
directly rather than taking an SDK dependency: the request shape is small and
stable, and it keeps the provider swap honest — nothing in the agent knows
which vendor is behind this.
"""

from __future__ import annotations

import os
import threading
import time
from typing import Any

import httpx
from pydantic import BaseModel

from app.agent.schema_tools import gemini_schema_for
from app.config import get_settings
from app.providers.base import LLMResponse, ProviderError, RateLimited

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

# The free tier is roughly 10 requests/minute. Two in flight leaves headroom
# for the retry path without tripping the limit on every run.
SAFE_CONCURRENCY = 2

# Concurrency alone does not bound the request *rate* — two fast workers can
# still burst well past 10/min. This paces every request, retries included.
MIN_REQUEST_INTERVAL = 6.5

MAX_RETRIES = 5
TIMEOUT_SECONDS = 120.0


class _RateGate:
    """Serializes request starts so they are at least `interval` apart.

    Shared by every thread using one provider instance, because the quota is
    per project, not per worker.
    """

    def __init__(self, interval: float) -> None:
        self.interval = interval
        self._lock = threading.Lock()
        self._next_allowed = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            sleep_for = max(0.0, self._next_allowed - now)
            # Reserve this slot before releasing, so concurrent callers queue
            # behind each other instead of all racing for the same instant.
            self._next_allowed = max(now, self._next_allowed) + self.interval
        if sleep_for:
            time.sleep(sleep_for)


class GeminiProvider:
    name = "gemini"
    default_model = "gemini-flash-latest"
    safe_concurrency = SAFE_CONCURRENCY

    def __init__(
        self,
        api_key: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        # `transport` exists so the retry and error paths can be exercised
        # offline with httpx.MockTransport instead of against the live API.
        self._transport = transport
        self._gate = _RateGate(MIN_REQUEST_INTERVAL)
        self.api_key = (
            api_key
            or get_settings().gemini_api_key
            or os.environ.get("GEMINI_API_KEY", "")
            or os.environ.get("GOOGLE_API_KEY", "")
        )
        if not self.api_key:
            raise ProviderError(
                "GEMINI_API_KEY is not set. Create a key at https://aistudio.google.com/apikey "
                "(no card required), then put it in .env as GEMINI_API_KEY."
            )

    # -- discovery -------------------------------------------------------

    def list_models(self) -> list[str]:
        """Model IDs this key can actually call.

        Worth having rather than hardcoding: the free-tier lineup changes, and
        a wrong guess otherwise surfaces as an opaque 404.
        """
        with httpx.Client(timeout=30.0, transport=self._transport) as client:
            response = client.get(
                f"{BASE_URL}/models", headers={"x-goog-api-key": self.api_key}
            )
        if response.status_code != 200:
            raise ProviderError(f"Could not list models ({response.status_code}): {response.text}")
        models = response.json().get("models", [])
        return sorted(
            m["name"].removeprefix("models/")
            for m in models
            if "generateContent" in m.get("supportedGenerationMethods", [])
        )

    # -- generation ------------------------------------------------------

    def generate_json(
        self,
        *,
        system: str,
        user: str,
        schema_model: type[BaseModel],
        model: str | None = None,
        effort: str | None = None,  # noqa: ARG002 - no Gemini equivalent; kept for the protocol
    ) -> LLMResponse:
        model = model or self.default_model
        schema = gemini_schema_for(schema_model)
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": schema,
                "temperature": 0,
            },
        }

        started = time.perf_counter()
        data = self._post_with_retry(f"{BASE_URL}/models/{model}:generateContent", payload)
        latency_ms = int((time.perf_counter() - started) * 1000)

        candidates = data.get("candidates") or []
        if not candidates:
            feedback = data.get("promptFeedback", {})
            raise ProviderError(f"Gemini returned no candidates. promptFeedback={feedback}")

        candidate = candidates[0]
        finish = candidate.get("finishReason")
        if finish not in (None, "STOP"):
            raise ProviderError(
                f"Gemini stopped early (finishReason={finish}). "
                "MAX_TOKENS means raise the output cap; SAFETY means the content was blocked."
            )

        parts = candidate.get("content", {}).get("parts") or []
        text = "".join(part.get("text", "") for part in parts)
        if not text.strip():
            raise ProviderError("Gemini returned an empty response body.")

        usage = data.get("usageMetadata", {})
        return LLMResponse(
            text=text,
            model=model,
            provider=self.name,
            input_tokens=usage.get("promptTokenCount", 0),
            output_tokens=usage.get("candidatesTokenCount", 0),
            cached_input_tokens=usage.get("cachedContentTokenCount", 0),
            latency_ms=latency_ms,
        )

    def _post_with_retry(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        headers = {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}
        delay = 2.0
        last_error = ""

        with httpx.Client(timeout=TIMEOUT_SECONDS, transport=self._transport) as client:
            for attempt in range(MAX_RETRIES):
                self._gate.wait()
                try:
                    response = client.post(url, json=payload, headers=headers)
                except httpx.TimeoutException as exc:
                    # Slow models and flaky connections both land here. Retry,
                    # then fail with something actionable rather than a traceback.
                    last_error = f"request timed out after {TIMEOUT_SECONDS:.0f}s ({exc!r})"
                    if attempt == MAX_RETRIES - 1:
                        raise ProviderError(
                            f"Gemini timed out {MAX_RETRIES} times. The model may be slow "
                            "to respond; try a lighter one (a *-flash-lite) or raise "
                            "TIMEOUT_SECONDS."
                        ) from exc
                    time.sleep(delay)
                    delay *= 2
                    continue
                except httpx.TransportError as exc:
                    last_error = f"transport error ({exc!r})"
                    if attempt == MAX_RETRIES - 1:
                        raise ProviderError(
                            f"Could not reach Gemini after {MAX_RETRIES} attempts: {exc}"
                        ) from exc
                    time.sleep(delay)
                    delay *= 2
                    continue

                if response.status_code == 200:
                    return response.json()

                if response.status_code == 404:
                    # Almost always a model ID that doesn't exist on this key.
                    # Say which ones do, instead of echoing a bare 404.
                    available = ", ".join(self.list_models()) or "(none returned)"
                    raise ProviderError(
                        f"Model not found. Models available to this key: {available}"
                    )

                if response.status_code == 429:
                    last_error = response.text
                    if attempt == MAX_RETRIES - 1:
                        raise RateLimited(
                            "Gemini free-tier rate limit hit and retries exhausted. "
                            "Lower --concurrency, or raise MIN_REQUEST_INTERVAL.",
                            retry_after=delay,
                        )
                    # Gemini usually says how long to wait; obey it when it does
                    # rather than guessing with backoff.
                    time.sleep(max(delay, _retry_delay_seconds(response)))
                    delay *= 2
                    continue

                if 500 <= response.status_code < 600:
                    last_error = response.text
                    if attempt == MAX_RETRIES - 1:
                        break
                    time.sleep(delay)
                    delay *= 2
                    continue

                raise ProviderError(f"Gemini error {response.status_code}: {response.text}")

        raise ProviderError(f"Gemini unavailable after {MAX_RETRIES} attempts: {last_error}")


def _retry_delay_seconds(response: httpx.Response) -> float:
    """Seconds Gemini asked us to wait, from its RetryInfo detail. 0.0 if absent."""
    try:
        details = response.json().get("error", {}).get("details", [])
    except ValueError:
        return 0.0
    for detail in details:
        raw = detail.get("retryDelay") if isinstance(detail, dict) else None
        if isinstance(raw, str) and raw.endswith("s"):
            try:
                return float(raw[:-1])
            except ValueError:
                continue
    return 0.0


def _main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Gemini provider utilities.")
    parser.add_argument(
        "--list-models", action="store_true", help="Print model IDs this key can call."
    )
    args = parser.parse_args()

    provider = GeminiProvider()
    if args.list_models:
        for name in provider.list_models():
            print(name)
    else:
        parser.print_help()


if __name__ == "__main__":
    _main()
