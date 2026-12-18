import pytest
from pydantic import BaseModel, Field, ValidationError

from app.agent.schema_tools import dereference, gemini_schema_for, json_schema_for
from app.schemas import (
    BudgetSignal,
    Classification,
    ExtractedDetails,
    Intent,
    Urgency,
)


def _walk_objects(node):
    if isinstance(node, dict):
        if node.get("type") == "object":
            yield node
        for value in node.values():
            yield from _walk_objects(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk_objects(item)


# --- Anthropic dialect -------------------------------------------------


def test_every_object_forbids_additional_properties():
    objects = list(_walk_objects(json_schema_for(Classification)))
    assert objects, "expected at least the root object"
    assert all(obj["additionalProperties"] is False for obj in objects)


def test_unsupported_numeric_constraints_are_stripped():
    confidence = json_schema_for(Classification)["properties"]["confidence"]
    assert "minimum" not in confidence
    assert "maximum" not in confidence
    assert confidence["type"] == "number"


def test_pydantic_still_enforces_the_stripped_bounds():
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


# --- dereferencing -----------------------------------------------------


def test_dereference_inlines_defs_and_drops_them():
    schema = dereference(Classification.model_json_schema())
    assert "$defs" not in schema
    assert "$ref" not in repr(schema)
    assert schema["properties"]["intent"]["enum"][0] == Intent.new_project.value


def test_dereference_rejects_a_ref_cycle():
    cyclic = {
        "type": "object",
        "properties": {"child": {"$ref": "#/$defs/Node"}},
        "$defs": {"Node": {"type": "object", "properties": {"child": {"$ref": "#/$defs/Node"}}}},
    }
    with pytest.raises(ValueError, match="max_depth"):
        dereference(cyclic)


def test_dereference_rejects_a_missing_definition():
    with pytest.raises(ValueError, match="missing definition"):
        dereference({"type": "object", "properties": {"a": {"$ref": "#/$defs/Nope"}}})


# --- Gemini dialect ----------------------------------------------------


def test_gemini_schema_keeps_field_names():
    # Regression: filtering dict keys against the allowed-key set once ate the
    # contents of `properties`, because field names are not schema keywords.
    schema = gemini_schema_for(Classification)
    assert set(schema["properties"]) == set(Classification.model_fields)


def test_gemini_schema_has_no_refs_or_additional_properties():
    rendered = repr(gemini_schema_for(Classification))
    assert "$ref" not in rendered
    assert "$defs" not in rendered
    assert "additionalProperties" not in rendered


def test_gemini_optional_fields_become_nullable():
    details = gemini_schema_for(Classification)["properties"]["details"]
    budget = details["properties"]["stated_budget"]
    assert budget["type"] == "string"
    assert budget["nullable"] is True
    assert "anyOf" not in budget


def test_gemini_required_list_excludes_optional_fields():
    details = gemini_schema_for(Classification)["properties"]["details"]
    assert "stated_budget" not in details.get("required", [])
    assert "intent" in gemini_schema_for(Classification)["required"]


def test_gemini_rejects_a_union_it_cannot_express():
    class Ambiguous(BaseModel):
        value: int | str = Field(default=0)

    with pytest.raises(ValueError, match="union"):
        gemini_schema_for(Ambiguous)
