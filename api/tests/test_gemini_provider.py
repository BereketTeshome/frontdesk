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


# --- rate limiting -----------------------------------------------------


def test_rate_gate_spaces_requests_without_sleeping_in_tests():
    from app.providers.gemini import _RateGate

    gate = _RateGate(interval=5.0)
    slept: list[float] = []
    import app.providers.gemini as mod

    original = mod.time.sleep
    mod.time.sleep = slept.append
    try:
        gate.wait()  # first call is free
        gate.wait()  # second waits a full interval
        gate.wait()  # third waits another
    finally:
        mod.time.sleep = original

    # The first call takes the slot immediately and never sleeps, so only the two
    # subsequent calls are recorded. Because sleep is stubbed, wall-clock time
    # does not advance between calls, so each reserved slot sits one interval
    # further out than the last: the waits are 1x and 2x the interval, not 1x
    # twice. What matters is that consecutive slots are exactly one interval apart.
    assert len(slept) == 2, slept
    assert abs(slept[0] - 5.0) < 0.1, slept
    assert abs((slept[1] - slept[0]) - 5.0) < 0.1, slept


def test_rate_gate_slots_do_not_collide_across_threads():
    from concurrent.futures import ThreadPoolExecutor

    from app.providers.gemini import _RateGate

    gate = _RateGate(interval=0.05)
    with ThreadPoolExecutor(max_workers=8) as pool:
        starts = list(pool.map(lambda _: (gate.wait(), __import__("time").monotonic())[1], range(8)))

    gaps = [b - a for a, b in zip(sorted(starts), sorted(starts)[1:])]
    assert all(g > 0.03 for g in gaps), gaps


def test_retry_delay_is_read_from_the_error_body():
    from app.providers.gemini import _retry_delay_seconds

    response = httpx.Response(
        429,
        json={
            "error": {
                "details": [
                    {"@type": "type.googleapis.com/google.rpc.QuotaFailure"},
                    {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "27s"},
                ]
            }
        },
    )
    assert _retry_delay_seconds(response) == 27.0


def test_retry_delay_absent_or_unparseable_is_zero():
    from app.providers.gemini import _retry_delay_seconds

    assert _retry_delay_seconds(httpx.Response(429, text="plain text")) == 0.0
    assert _retry_delay_seconds(httpx.Response(429, json={"error": {}})) == 0.0
