"""Phase 2: draft a reply grounded in the business's own documents."""

from __future__ import annotations

from app.agent.draft_prompts import DRAFTER_ROLE, draft_request_block, knowledge_block
from app.agent.verify import GroundingReport, verify_draft
from app.config import get_settings
from app.providers.base import LLMProvider, ProviderError
from app.providers.registry import get_provider
from app.schemas import (
    Classification,
    DraftRecord,
    Enquiry,
    KnowledgeDoc,
    ReplyDraft,
)

MAX_BODY_CHARS = 20_000


def build_drafter_prompt(knowledge: list[KnowledgeDoc]) -> str:
    """Stable role first, then the documents.

    Same ordering rationale as triage: the role is identical for every tenant,
    so keeping it first leaves a shared cacheable prefix.
    """
    return f"{DRAFTER_ROLE}\n\n{knowledge_block(knowledge)}"


def draft_reply(
    enquiry: Enquiry,
    classification: Classification,
    knowledge: list[KnowledgeDoc],
    *,
    provider: LLMProvider | None = None,
    provider_name: str | None = None,
    model: str | None = None,
) -> tuple[DraftRecord, GroundingReport]:
    """Draft a reply and check it against the documents.

    Returns the draft together with its grounding report rather than raising on
    a poorly grounded draft: the reviewer should see what the agent wrote *and*
    why it is suspect. Silently discarding it would hide the failure mode this
    phase exists to measure.
    """
    settings = get_settings()
    provider = provider or get_provider(provider_name)
    model = model or settings.frontdesk_model or provider.default_model

    body = enquiry.body[:MAX_BODY_CHARS]
    sender = enquiry.sender_email or enquiry.sender_name

    response = provider.generate_json(
        system=build_drafter_prompt(knowledge),
        user=draft_request_block(enquiry.subject, body, sender, classification),
        schema_model=ReplyDraft,
        model=model,
    )

    try:
        draft = ReplyDraft.model_validate_json(response.text)
    except ValueError as exc:
        raise ProviderError(
            f"{provider.name} returned a draft that does not match the schema: {exc}"
        ) from exc

    report = verify_draft(draft, knowledge, enquiry_text=f"{enquiry.subject or ''}\n{body}")

    record = DraftRecord(
        enquiry_id=enquiry.id,
        draft=draft,
        provider=response.provider,
        model=response.model,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        latency_ms=response.latency_ms,
    )
    return record, report


def _main() -> None:
    import argparse
    import json
    import sys

    from app.agent.classify import classify
    from app.sample_business import SAMPLE_PROFILE
    from app.sample_knowledge import SAMPLE_KNOWLEDGE

    parser = argparse.ArgumentParser(description="Triage an enquiry, then draft a reply.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", help="Path to a plain-text enquiry body.")
    source.add_argument("--text", help="Enquiry body passed inline.")
    parser.add_argument("--subject", default=None)
    parser.add_argument("--model", default=None)
    args = parser.parse_args()

    body = args.text
    if args.file:
        with open(args.file, encoding="utf-8") as handle:
            body = handle.read()

    enquiry = Enquiry(id="cli", subject=args.subject, body=body)
    triage = classify(enquiry, SAMPLE_PROFILE, model=args.model)
    record, report = draft_reply(
        enquiry, triage.classification, SAMPLE_KNOWLEDGE, model=args.model
    )

    print("--- triage ---")
    print(f"intent={triage.classification.intent.value} "
          f"qualified={triage.classification.qualified} "
          f"needs_human={triage.classification.needs_human}")
    print("\n--- draft ---")
    print(record.draft.body)
    print("\n--- claims ---")
    for claim in record.draft.claims:
        print(f"  [{claim.source_doc_id}] {claim.statement}")
    if record.draft.open_questions:
        print("\n--- open questions ---")
        for question in record.draft.open_questions:
            print(f"  {question}")
    print(f"\naction={record.draft.recommended_action.value} "
          f"confidence={record.draft.confidence}")
    print(f"grounding: {report.describe()}")

    if "--json" in sys.argv:
        json.dump(record.model_dump(mode="json"), sys.stdout, indent=2)


if __name__ == "__main__":
    _main()
