"""Anthropic provider. Not the default — kept so the swap stays real.

Costs money, so the project develops against a free tier and this is here for
the comparison run once there's budget.
"""

from __future__ import annotations

import time
from pydantic import BaseModel

from app.agent.schema_tools import json_schema_for
from app.config import get_settings
from app.providers.base import LLMResponse, ProviderError, RateLimited

MAX_TOKENS = 16000


class AnthropicProvider:
    name = "anthropic"
    default_model = "claude-opus-5"
    safe_concurrency = 4

    def __init__(self, api_key: str | None = None) -> None:
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover - dependency is declared
            raise ProviderError("The `anthropic` package is not installed.") from exc

        self._anthropic = anthropic
        key = api_key or get_settings().anthropic_api_key
        try:
            # With no explicit key the SDK resolves its own chain, including the
            # profile written by `ant auth login`.
            self.client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()
        except Exception as exc:  # noqa: BLE001 - re-raised with an instruction
            raise ProviderError(
                "No Anthropic credentials found. Run `ant auth login`, or set "
                "ANTHROPIC_API_KEY in .env."
            ) from exc

    def generate_json(
        self,
        *,
        system: str,
        user: str,
        schema_model: type[BaseModel],
        model: str | None = None,
        effort: str | None = None,
    ) -> LLMResponse:
        model = model or self.default_model
        schema = json_schema_for(schema_model)
        started = time.perf_counter()
        try:
            response = self.client.messages.create(
                model=model,
                max_tokens=MAX_TOKENS,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                output_config={
                    "effort": effort or get_settings().frontdesk_effort,
                    "format": {"type": "json_schema", "schema": schema},
                },
                messages=[{"role": "user", "content": user}],
            )
        except self._anthropic.RateLimitError as exc:
            raise RateLimited(str(exc)) from exc
        except self._anthropic.APIError as exc:
            raise ProviderError(f"Anthropic error: {exc}") from exc
        latency_ms = int((time.perf_counter() - started) * 1000)

        if response.stop_reason == "refusal":
            raise ProviderError(f"Model declined the request: {response.stop_details}")
        if response.stop_reason == "max_tokens":
            raise ProviderError("Response truncated; raise MAX_TOKENS.")

        text = next((b.text for b in response.content if b.type == "text"), "")
        if not text.strip():
            raise ProviderError("No text block in the Anthropic response.")

        return LLMResponse(
            text=text,
            model=model,
            provider=self.name,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            cached_input_tokens=getattr(response.usage, "cache_read_input_tokens", 0) or 0,
            latency_ms=latency_ms,
        )
