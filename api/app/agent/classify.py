"""Phase 1: turn one raw enquiry into a structured, auditable verdict."""

from __future__ import annotations

import time

import anthropic

from app.agent.prompts import AGENT_ROLE, business_rules_block, enquiry_block
from app.agent.schema_tools import json_schema_for
from app.config import get_settings
from app.schemas import (
    BusinessProfile,
    Classification,
    ClassificationRecord,
    Enquiry,
)

MAX_TOKENS = 16000

# Enquiries are short; the system prompt is the long, stable part. Capping input
# keeps a pasted thread or a mail-bomb from blowing up cost on a single message.
MAX_BODY_CHARS = 20_000


def _client() -> anthropic.Anthropic:
    """Build a client, preferring an explicit key but falling back to the SDK chain.

    With no key in .env the SDK resolves credentials itself: ANTHROPIC_API_KEY
    from the environment, then ANTHROPIC_AUTH_TOKEN, then the profile written by
    `ant auth login`. That last one is the reason this falls back rather than
    failing — it means no long-lived secret has to sit in a file.
    """
    settings = get_settings()
    if settings.anthropic_api_key:
        return anthropic.Anthropic(api_key=settings.anthropic_api_key)
    try:
        return anthropic.Anthropic()
    except Exception as exc:  # noqa: BLE001 - re-raised with a usable instruction
        raise RuntimeError(
            "No Anthropic credentials found. Either run `ant auth login`, or copy "
            "`.env.example` to `.env` and set ANTHROPIC_API_KEY. "
            "Run `ant auth status` to see which source is active."
        ) from exc


def _system_blocks(profile: BusinessProfile) -> list[dict]:
    """Stable role first, per-tenant rules second, cache breakpoint at the end.

    Both halves are stable across requests for a given business, so the whole
    system prompt is one cacheable prefix. Short prompts fall under the model's
    minimum and silently will not cache — check `cache_read_input_tokens`
    rather than assuming a hit.
    """
    return [
        {"type": "text", "text": AGENT_ROLE},
        {
            "type": "text",
            "text": business_rules_block(profile),
            "cache_control": {"type": "ephemeral"},
        },
    ]


def classify(
    enquiry: Enquiry,
    profile: BusinessProfile,
    *,
    model: str | None = None,
    effort: str | None = None,
    client: anthropic.Anthropic | None = None,
) -> ClassificationRecord:
    """Classify one enquiry. Raises on API or validation failure — the caller decides."""
    settings = get_settings()
    model = model or settings.frontdesk_model
    effort = effort or settings.frontdesk_effort
    client = client or _client()

    body = enquiry.body[:MAX_BODY_CHARS]
    sender = enquiry.sender_email or enquiry.sender_name

    started = time.perf_counter()
    response = client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        system=_system_blocks(profile),
        output_config={
            "effort": effort,
            "format": {
                "type": "json_schema",
                "schema": json_schema_for(Classification),
            },
        },
        messages=[
            {
                "role": "user",
                "content": enquiry_block(enquiry.subject, body, sender),
            }
        ],
    )
    latency_ms = int((time.perf_counter() - started) * 1000)

    if response.stop_reason == "refusal":
        raise RuntimeError(f"Model declined to classify {enquiry.id}: {response.stop_details}")
    if response.stop_reason == "max_tokens":
        raise RuntimeError(f"Response truncated for {enquiry.id}; raise MAX_TOKENS.")

    text = next((b.text for b in response.content if b.type == "text"), None)
    if text is None:
        raise RuntimeError(f"No text block in response for {enquiry.id}.")

    return ClassificationRecord(
        enquiry_id=enquiry.id,
        classification=Classification.model_validate_json(text),
        model=model,
        effort=effort,
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
        cache_read_input_tokens=getattr(response.usage, "cache_read_input_tokens", 0) or 0,
        latency_ms=latency_ms,
    )


def _main() -> None:
    import argparse
    import json
    import sys

    from app.sample_business import SAMPLE_PROFILE

    parser = argparse.ArgumentParser(description="Classify one enquiry.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", help="Path to a plain-text enquiry body.")
    source.add_argument("--text", help="Enquiry body passed inline.")
    parser.add_argument("--subject", default=None)
    parser.add_argument("--effort", default=None)
    args = parser.parse_args()

    body = args.text
    if args.file:
        with open(args.file, encoding="utf-8") as handle:
            body = handle.read()

    record = classify(
        Enquiry(id="cli", subject=args.subject, body=body),
        SAMPLE_PROFILE,
        effort=args.effort,
    )
    json.dump(record.model_dump(mode="json"), sys.stdout, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    _main()
