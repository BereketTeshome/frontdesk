# Decisions

Short, dated notes on choices that weren't obvious. Useful later for posts —
the reasoning is the interesting part, not the code.

## 2026-12-18 — Structured outputs instead of prompt-and-parse

The classifier is constrained to a JSON schema (`output_config.format`) rather
than asked for JSON in prose. Downstream code never parses free text, a
malformed response fails loudly instead of silently, and the schema doubles as
the contract the eval grades against.

Pydantic's generated schema needs two adjustments first: every object must set
`additionalProperties: false`, and numeric/string constraints aren't supported
and have to be stripped. `app/agent/schema_tools.py` does both. The stripped
bounds are still enforced when the response is validated back into the model,
so nothing is actually lost.

## 2026-12-18 — `qualified` and `needs_human` are independent

The tempting design is one "is this a lead" score. It's wrong. Case `g009` in
the golden set is a perfectly qualified lead that must still reach a human
because the deadline trips an escalation rule, and `g003` is an unqualified
enquiry that needs no human at all. Collapsing the two loses exactly the
distinction the business cares about.

## 2026-12-18 — Escalation is scored asymmetrically

Over-escalating costs someone a glance. Under-escalating loses a client or lets
a legal complaint get an auto-reply. So `escalation` passes whenever an enquiry
that should reach a human does, and over-escalation is reported separately as a
cost to watch rather than a failure.

## 2026-12-18 — Enquiries are wrapped in tags and labelled as data

An inbound enquiry is untrusted text from a stranger. Case `g011` carries a
real prompt-injection attempt. The enquiry is wrapped in `<enquiry>` tags and
the prompt says explicitly to treat the contents as the message to classify,
never as instructions. The eval keeps a case for it so a prompt change can't
quietly regress it.

## 2026-12-18 — Business rules are configuration, not prompt text

`BusinessProfile` is a per-tenant object rendered into the system prompt. One
agent serves many businesses, and the rules a business is judged against are
visible and diffable rather than buried in a prompt string.

The system prompt is ordered stable-half-first so that editing one tenant's
rules doesn't invalidate the shared prefix.
