"""End-to-end coverage of `classify` with a stub provider — no network."""

import json

import pytest
from pydantic import BaseModel

from app.agent.classify import build_system_prompt, classify
from app.providers.base import LLMResponse, ProviderError
from app.sample_business import SAMPLE_PROFILE
from app.schemas import Enquiry

VALID_PAYLOAD = {
    "intent": "new_project",
    "qualified": True,
    "reasoning": "Asks for a customer portal, states a 40k budget.",
    "urgency": "medium",
    "budget_signal": "stated_above_minimum",
    "details": {
        "contact_name": "Daniel",
        "company": "Pennine Freight",
        "services_requested": ["Custom web application development"],
        "stated_budget": "around 40k",
        "stated_timeline": "new year",
    },
    "needs_human": False,
    "confidence": 0.9,
    "summary": "Haulage firm wants a customer portal, ~40k.",
}


class StubProvider:
    name = "stub"
    default_model = "stub-1"
    safe_concurrency = 1

    def __init__(self, text: str):
        self.text = text
        self.last_call: dict | None = None

    def generate_json(self, *, system, user, schema_model, model=None, effort=None):
        assert issubclass(schema_model, BaseModel)
        self.last_call = {"system": system, "user": user, "model": model, "effort": effort}
        return LLMResponse(
            text=self.text,
            model=model or self.default_model,
            provider=self.name,
            input_tokens=100,
            output_tokens=50,
            latency_ms=7,
        )


ENQUIRY = Enquiry(id="t1", subject="Portal", body="We need a customer portal, budget 40k.")


def test_valid_response_becomes_a_record():
    provider = StubProvider(json.dumps(VALID_PAYLOAD))
    record = classify(ENQUIRY, SAMPLE_PROFILE, provider=provider)

    assert record.enquiry_id == "t1"
    assert record.provider == "stub"
    assert record.classification.qualified is True
    assert record.classification.details.company == "Pennine Freight"
    assert record.input_tokens == 100


def test_schema_violating_response_raises_rather_than_guessing():
    # confidence out of range — the model obeyed the shape but not the bounds.
    bad = {**VALID_PAYLOAD, "confidence": 4.2}
    with pytest.raises(ProviderError, match="does not match the schema"):
        classify(ENQUIRY, SAMPLE_PROFILE, provider=StubProvider(json.dumps(bad)))


def test_non_json_response_raises():
    with pytest.raises(ProviderError, match="does not match the schema"):
        classify(ENQUIRY, SAMPLE_PROFILE, provider=StubProvider("Sure! Here you go:"))


def test_oversized_body_is_truncated_before_it_reaches_the_provider():
    from app.agent.classify import MAX_BODY_CHARS

    provider = StubProvider(json.dumps(VALID_PAYLOAD))
    huge = Enquiry(id="t2", body="x" * (MAX_BODY_CHARS + 5_000))
    classify(huge, SAMPLE_PROFILE, provider=provider)

    assert provider.last_call["user"].count("x") == MAX_BODY_CHARS


def test_system_prompt_carries_role_then_rules():
    prompt = build_system_prompt(SAMPLE_PROFILE)
    assert prompt.index("You triage inbound enquiries") < prompt.index("# The business")
    assert SAMPLE_PROFILE.minimum_engagement in prompt
