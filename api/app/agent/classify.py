"""Phase 1: turn one raw enquiry into a structured, auditable verdict."""

from __future__ import annotations

from app.agent.prompts import AGENT_ROLE, business_rules_block, enquiry_block
from app.config import get_settings
from app.providers.base import LLMProvider, ProviderError
from app.providers.registry import get_provider
from app.schemas import (
    BusinessProfile,
    Classification,
    ClassificationRecord,
    Enquiry,
)

# Enquiries are short; the system prompt is the long, stable part. Capping input
# keeps a pasted thread or a mail-bomb from blowing up cost on a single message.
MAX_BODY_CHARS = 20_000


def build_system_prompt(profile: BusinessProfile) -> str:
    """Stable role first, per-tenant rules second.

    Ordered this way so that on providers with prefix caching, one business
    editing its rules does not invalidate the shared half.
    """
    return f"{AGENT_ROLE}\n\n{business_rules_block(profile)}"


def classify(
    enquiry: Enquiry,
    profile: BusinessProfile,
    *,
    provider: LLMProvider | None = None,
    provider_name: str | None = None,
    model: str | None = None,
    effort: str | None = None,
) -> ClassificationRecord:
    """Classify one enquiry. Raises on provider or validation failure.

    No fallback verdict: a confident-looking default would be worse than an
    error, because the queue cannot tell the two apart.
    """
    settings = get_settings()
    provider = provider or get_provider(provider_name)
    model = model or settings.frontdesk_model or provider.default_model

    body = enquiry.body[:MAX_BODY_CHARS]
    sender = enquiry.sender_email or enquiry.sender_name

    response = provider.generate_json(
        system=build_system_prompt(profile),
        user=enquiry_block(enquiry.subject, body, sender),
        schema_model=Classification,
        model=model,
        effort=effort,
    )

    try:
        classification = Classification.model_validate_json(response.text)
    except ValueError as exc:
        raise ProviderError(
            f"{provider.name} returned JSON that does not match the schema: {exc}"
        ) from exc

    return ClassificationRecord(
        enquiry_id=enquiry.id,
        classification=classification,
        provider=response.provider,
        model=response.model,
        effort=effort or settings.frontdesk_effort,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        cache_read_input_tokens=response.cached_input_tokens,
        latency_ms=response.latency_ms,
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
    parser.add_argument("--provider", default=None)
    parser.add_argument("--model", default=None)
    parser.add_argument("--effort", default=None)
    args = parser.parse_args()

    body = args.text
    if args.file:
        with open(args.file, encoding="utf-8") as handle:
            body = handle.read()

    record = classify(
        Enquiry(id="cli", subject=args.subject, body=body),
        SAMPLE_PROFILE,
        provider_name=args.provider,
        model=args.model,
        effort=args.effort,
    )
    json.dump(record.model_dump(mode="json"), sys.stdout, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    _main()
