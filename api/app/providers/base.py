"""The contract every model provider implements.

The agent asks for one thing: JSON matching a schema, given a system prompt and
a user message. Everything provider-specific — auth, request shape, schema
dialect, token accounting — lives behind this.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel


class ProviderError(RuntimeError):
    """A provider could not return usable JSON. Carries a human-actionable message."""


class RateLimited(ProviderError):
    """The provider refused because of rate limits. Retryable after `retry_after`."""

    def __init__(self, message: str, retry_after: float = 0.0) -> None:
        super().__init__(message)
        self.retry_after = retry_after


@dataclass
class LLMResponse:
    text: str
    model: str
    provider: str
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0
    latency_ms: int = 0


class LLMProvider(Protocol):
    name: str
    default_model: str

    # Free tiers are rate-limited per minute, so the eval runner asks the
    # provider how hard it may be pushed rather than hardcoding a number.
    safe_concurrency: int

    def generate_json(
        self,
        *,
        system: str,
        user: str,
        schema_model: type[BaseModel],
        model: str | None = None,
        effort: str | None = None,
    ) -> LLMResponse:
        """Return JSON conforming to `schema_model`. Raise ProviderError if it can't.

        Takes the Pydantic model rather than a rendered schema so each provider
        converts to its own dialect — the caller should not have to know which
        vendor wants `additionalProperties` and which wants `nullable`.
        """
        ...
