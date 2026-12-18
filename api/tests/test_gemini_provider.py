"""Offline coverage of the Gemini provider's HTTP behaviour via MockTransport."""

import json

import httpx
import pytest

from app.providers.base import ProviderError, RateLimited
from app.providers.gemini import GeminiProvider
from app.schemas import Classification

PAYLOAD = {
    "intent": "spam",
    "qualified": False,
    "reasoning": "Unsolicited bulk message.",
    "urgency": "low",
    "budget_signal": "none",
    "details": {
        "contact_name": None,
        "company": None,
        "services_requested": [],
        "stated_budget": None,
        "stated_timeline": None,
    },
    "needs_human": False,
    "confidence": 0.95,
    "summary": "Spam.",
}


def _ok_response() -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "candidates": [
                {"content": {"parts": [{"text": json.dumps(PAYLOAD)}]}, "finishReason": "STOP"}
            ],
            "usageMetadata": {"promptTokenCount": 800, "candidatesTokenCount": 120},
        },
    )


def _provider(handler) -> GeminiProvider:
    return GeminiProvider(api_key="test-key", transport=httpx.MockTransport(handler))


def _generate(provider: GeminiProvider):
    return provider.generate_json(
        system="sys", user="usr", schema_model=Classification, model="test-model"
    )


def test_successful_call_maps_usage_metadata():
    response = _generate(_provider(lambda request: _ok_response()))
    assert json.loads(response.text)["intent"] == "spam"
    assert response.input_tokens == 800
    assert response.output_tokens == 120
    assert response.provider == "gemini"


def test_rate_limit_is_retried_then_succeeds(monkeypatch):
    monkeypatch.setattr("app.providers.gemini.time.sleep", lambda _: None)
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return _ok_response() if calls["n"] > 2 else httpx.Response(429, text="quota")

    assert _generate(_provider(handler)).output_tokens == 120
    assert calls["n"] == 3


def test_persistent_rate_limit_raises_rate_limited(monkeypatch):
    monkeypatch.setattr("app.providers.gemini.time.sleep", lambda _: None)
    with pytest.raises(RateLimited, match="rate limit"):
        _generate(_provider(lambda request: httpx.Response(429, text="quota")))


def test_timeout_is_retried_then_reported_as_provider_error(monkeypatch):
    # Regression: an httpx.ReadTimeout used to escape as a raw traceback.
    monkeypatch.setattr("app.providers.gemini.time.sleep", lambda _: None)
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        raise httpx.ReadTimeout("too slow", request=request)

    with pytest.raises(ProviderError, match="timed out"):
        _generate(_provider(handler))
    assert calls["n"] > 1, "expected retries before giving up"


def test_unknown_model_reports_what_the_key_can_call():
    def handler(request):
        if request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "name": "models/gemini-3.5-flash-lite",
                            "supportedGenerationMethods": ["generateContent"],
                        },
                        {"name": "models/lyria-4", "supportedGenerationMethods": ["predict"]},
                    ]
                },
            )
        return httpx.Response(404, text="not found")

    with pytest.raises(ProviderError, match="gemini-3.5-flash-lite"):
        _generate(_provider(handler))


def test_blocked_or_truncated_response_raises():
    def handler(request):
        return httpx.Response(
            200, json={"candidates": [{"content": {"parts": []}, "finishReason": "SAFETY"}]}
        )

    with pytest.raises(ProviderError, match="finishReason=SAFETY"):
        _generate(_provider(handler))


def test_missing_api_key_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr("app.providers.gemini.get_settings", lambda: type("S", (), {"gemini_api_key": ""})())
    with pytest.raises(ProviderError, match="aistudio.google.com"):
        GeminiProvider()
