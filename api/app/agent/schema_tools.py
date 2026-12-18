"""Turn a Pydantic model into the schema dialect a given provider accepts.

Pydantic emits one JSON Schema. Providers disagree about it:

- Anthropic wants `additionalProperties: false` on every object, and rejects
  numeric/string constraints.
- Gemini wants a flat OpenAPI subset: no `$ref`/`$defs`, no
  `additionalProperties`, and optionality expressed as `nullable` rather than
  an `anyOf` with a null branch.

Both start from the same model, so the schema stays single-source.
"""

from __future__ import annotations

import copy
from typing import Any

from pydantic import BaseModel

UNSUPPORTED_KEYWORDS = {
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "multipleOf",
    "minLength",
    "maxLength",
    "pattern",
    "minItems",
    "maxItems",
    "uniqueItems",
}

# The subset Gemini's responseSchema accepts. Anything else is dropped.
GEMINI_KEYS = {
    "type",
    "description",
    "nullable",
    "enum",
    "items",
    "properties",
    "required",
}


def _harden(node: Any) -> Any:
    if isinstance(node, dict):
        cleaned = {k: _harden(v) for k, v in node.items() if k not in UNSUPPORTED_KEYWORDS}
        if cleaned.get("type") == "object":
            cleaned["additionalProperties"] = False
        return cleaned
    if isinstance(node, list):
        return [_harden(item) for item in node]
    return node


def json_schema_for(model: type[BaseModel]) -> dict[str, Any]:
    """Anthropic dialect: refs kept, objects closed, unsupported constraints stripped.

    Constraints removed here (e.g. the 0..1 bound on `confidence`) are still
    enforced when the response is validated back into the Pydantic model.
    """
    return _harden(model.model_json_schema())


def dereference(schema: dict[str, Any], *, max_depth: int = 12) -> dict[str, Any]:
    """Inline every `$ref` against the schema's own `$defs`, dropping `$defs`.

    Raises on a ref cycle rather than recursing forever — the API rejects
    recursive schemas anyway, so failing here gives a clearer message.
    """
    defs = schema.get("$defs", {})

    def walk(node: Any, depth: int) -> Any:
        if depth > max_depth:
            raise ValueError(
                "Schema nesting exceeded max_depth; a recursive model cannot be "
                "expressed in this dialect."
            )
        if isinstance(node, dict):
            ref = node.get("$ref")
            if isinstance(ref, str):
                if not ref.startswith("#/$defs/"):
                    raise ValueError(f"Cannot resolve external ref: {ref}")
                name = ref.removeprefix("#/$defs/")
                if name not in defs:
                    raise ValueError(f"Ref points at a missing definition: {ref}")
                # Sibling keys alongside $ref (e.g. a per-field description)
                # override the definition's own.
                merged = {**copy.deepcopy(defs[name]), **{k: v for k, v in node.items() if k != "$ref"}}
                return walk(merged, depth + 1)
            return {k: walk(v, depth + 1) for k, v in node.items() if k != "$defs"}
        if isinstance(node, list):
            return [walk(item, depth + 1) for item in node]
        return node

    return walk(schema, 0)


def _collapse_nullable(node: dict[str, Any]) -> dict[str, Any]:
    """Rewrite Pydantic's `anyOf: [T, null]` as Gemini's `nullable: true`."""
    options = node.get("anyOf")
    if not isinstance(options, list):
        return node

    non_null = [o for o in options if isinstance(o, dict) and o.get("type") != "null"]
    has_null = len(non_null) < len(options)
    if len(non_null) != 1:
        # A genuine union of two real types has no Gemini equivalent. Surface it
        # rather than silently picking a branch.
        raise ValueError(
            f"Gemini schemas cannot express a union of {len(non_null)} non-null types."
        )

    collapsed = {**{k: v for k, v in node.items() if k != "anyOf"}, **non_null[0]}
    if has_null:
        collapsed["nullable"] = True
    return collapsed


# Keys whose values are data, not nested schemas — recursing into them would
# filter field names and enum members against GEMINI_KEYS and delete them.
_LITERAL_KEYS = {"enum", "required", "description", "type", "nullable"}


def _to_gemini(node: Any) -> Any:
    if not isinstance(node, dict):
        return node

    node = _collapse_nullable(node)
    cleaned: dict[str, Any] = {}
    for key, value in node.items():
        if key not in GEMINI_KEYS:
            continue
        if key == "properties" and isinstance(value, dict):
            cleaned[key] = {name: _to_gemini(sub) for name, sub in value.items()}
        elif key in _LITERAL_KEYS:
            cleaned[key] = value
        else:
            cleaned[key] = _to_gemini(value)

    if cleaned.get("type") == "object" and "properties" not in cleaned:
        cleaned["properties"] = {}
    return cleaned


def gemini_schema_for(model: type[BaseModel]) -> dict[str, Any]:
    """Gemini dialect: refs inlined, optionality as `nullable`, keys narrowed."""
    return _to_gemini(dereference(model.model_json_schema()))
