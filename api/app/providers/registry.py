"""Provider lookup by name."""

from __future__ import annotations

from app.config import get_settings
from app.providers.base import LLMProvider, ProviderError

_BUILDERS = {}


def _build_gemini() -> LLMProvider:
    from app.providers.gemini import GeminiProvider

    return GeminiProvider()


def _build_anthropic() -> LLMProvider:
    from app.providers.anthropic_provider import AnthropicProvider

    return AnthropicProvider()


_BUILDERS = {"gemini": _build_gemini, "anthropic": _build_anthropic}


def available() -> list[str]:
    return sorted(_BUILDERS)


def get_provider(name: str | None = None) -> LLMProvider:
    """Build the named provider, or the one configured in the environment.

    Built per call rather than cached so the eval runner can sweep providers
    inside one process.
    """
    name = (name or get_settings().frontdesk_provider).lower()
    builder = _BUILDERS.get(name)
    if builder is None:
        raise ProviderError(f"Unknown provider {name!r}. Available: {', '.join(available())}")
    return builder()
