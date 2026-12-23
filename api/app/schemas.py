"""Schemas for enquiries, the business's qualification rules, and the agent's output.

`Classification` is the structured-output contract: the model is constrained to
this shape, so downstream code never parses prose.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class Intent(str, Enum):
    """What the sender wants. Definitions live in the prompt, not here.

    `support_request` was removed: it overlapped with `existing_client` by
    construction, since any current client with a problem fits both. One axis
    per field - these categories describe what the sender wants, and who they
    are is decided by the `existing_client` precedence rule.
    """

    new_project = "new_project"
    pricing_question = "pricing_question"
    existing_client = "existing_client"
    partnership = "partnership"
    recruitment = "recruitment"
    vendor_pitch = "vendor_pitch"
    spam = "spam"
    other = "other"


class Urgency(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class BudgetSignal(str, Enum):
    """What the enquiry tells us about money — not what we guess it's worth."""

    stated_above_minimum = "stated_above_minimum"
    stated_below_minimum = "stated_below_minimum"
    implied_but_unstated = "implied_but_unstated"
    none = "none"


class BusinessProfile(BaseModel):
    """The rules a given business qualifies against.

    This is per-tenant configuration, not prompt text — it gets rendered into
    the system prompt so one agent serves many businesses.
    """

    name: str
    what_we_do: str = Field(description="One paragraph a stranger would understand.")
    services: list[str]
    minimum_engagement: str = Field(
        description="Stated in the business's own words, e.g. 'GBP 5,000 project minimum'."
    )
    out_of_scope: list[str] = Field(
        default_factory=list,
        description="Work the business declines regardless of budget.",
    )
    escalate_when: list[str] = Field(
        default_factory=list,
        description="Conditions that always require a human, however confident the agent is.",
    )


class Enquiry(BaseModel):
    """A single inbound message, normalized from email or a contact form."""

    id: str
    received_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    source: Literal["email", "form", "manual"] = "email"
    sender_name: str | None = None
    sender_email: str | None = None
    subject: str | None = None
    body: str


class ExtractedDetails(BaseModel):
    """Facts stated in the enquiry. Null means the enquiry did not say."""

    contact_name: str | None = None
    company: str | None = None
    services_requested: list[str] = Field(default_factory=list)
    stated_budget: str | None = Field(
        default=None, description="Verbatim, e.g. 'around 10k'. Do not normalize or infer."
    )
    stated_timeline: str | None = Field(
        default=None, description="Verbatim, e.g. 'before end of Q1'."
    )


class Classification(BaseModel):
    """The agent's structured verdict on one enquiry."""

    intent: Intent
    qualified: bool = Field(
        description="True only if this is work the business would take on, per its rules."
    )
    reasoning: str = Field(
        description="Two or three sentences explaining the verdict, citing the enquiry."
    )
    urgency: Urgency
    budget_signal: BudgetSignal
    details: ExtractedDetails
    needs_human: bool = Field(
        description="True when a person must look at this before anything is sent."
    )
    confidence: float = Field(
        ge=0.0, le=1.0, description="How confident the agent is in `intent` and `qualified`."
    )
    summary: str = Field(description="One sentence a busy owner could read in the queue.")


class ClassificationRecord(BaseModel):
    """A classification plus what it cost and which configuration produced it."""

    enquiry_id: str
    classification: Classification
    provider: str
    model: str
    effort: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    latency_ms: int = 0


# --- Phase 2: grounded reply drafting -------------------------------------


class KnowledgeDoc(BaseModel):
    """One document from the business's own material.

    Deliberately flat text rather than chunks: a small business's knowledge base
    is a handful of short documents, and chunking buys nothing until it stops
    fitting in a prompt.
    """

    id: str = Field(description="Stable, human-readable, e.g. 'pricing-engagements'.")
    title: str
    text: str


class Claim(BaseModel):
    """A factual assertion in the draft, tied to the document that supports it.

    This is what makes grounding checkable without a second model judging the
    first: `source_doc_id` either names a real document or it does not.
    """

    statement: str = Field(description="The claim as made in the reply, in one sentence.")
    source_doc_id: str = Field(description="id of the knowledge document supporting it.")


class ReplyAction(str, Enum):
    send_after_review = "send_after_review"
    needs_human_rewrite = "needs_human_rewrite"
    do_not_reply = "do_not_reply"


class ReplyDraft(BaseModel):
    """A drafted reply plus everything needed to audit it before sending."""

    body: str = Field(description="The reply itself, ready for a human to read.")
    claims: list[Claim] = Field(
        default_factory=list,
        description="Every factual claim the reply makes about this business.",
    )
    open_questions: list[str] = Field(
        default_factory=list,
        description="What the enquiry asked that the documents do not answer.",
    )
    recommended_action: ReplyAction
    confidence: float = Field(ge=0.0, le=1.0)


class DraftRecord(BaseModel):
    """A draft plus what it cost and which configuration produced it."""

    enquiry_id: str
    draft: ReplyDraft
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
