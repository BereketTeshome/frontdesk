"""Turn a Pydantic model into a schema the structured-outputs API accepts.

Pydantic emits `$defs`/`$ref` (supported) but does not set
`additionalProperties: false`, which the API requires on every object.
"""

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
    """JSON Schema for `model`, with API-unsupported constraints stripped.

    Constraints removed here (e.g. the 0..1 bound on `confidence`) are still
    enforced when the response is validated back into the Pydantic model.
    """
    return _harden(model.model_json_schema())
