from app.agent.schema_tools import json_schema_for
from app.schemas import Classification


def _walk_objects(node):
    if isinstance(node, dict):
        if node.get("type") == "object":
            yield node
        for value in node.values():
            yield from _walk_objects(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk_objects(item)


def test_every_object_forbids_additional_properties():
    schema = json_schema_for(Classification)
    objects = list(_walk_objects(schema))
    assert objects, "expected at least the root object"
    assert all(obj["additionalProperties"] is False for obj in objects)


def test_unsupported_numeric_constraints_are_stripped():
    # `confidence` is declared ge=0 le=1; the API rejects those keywords.
    schema = json_schema_for(Classification)
    confidence = schema["properties"]["confidence"]
    assert "minimum" not in confidence
    assert "maximum" not in confidence
    assert confidence["type"] == "number"


def test_pydantic_still_enforces_the_stripped_bounds():
    import pytest
    from pydantic import ValidationError

    from app.schemas import BudgetSignal, ExtractedDetails, Intent, Urgency

    with pytest.raises(ValidationError):
        Classification(
            intent=Intent.spam,
            qualified=False,
            reasoning="r",
            urgency=Urgency.low,
            budget_signal=BudgetSignal.none,
            details=ExtractedDetails(),
            needs_human=False,
            confidence=1.5,
            summary="s",
        )
