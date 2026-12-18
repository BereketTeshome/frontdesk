# Phase 1 — Ingest and classify

## What it does

Raw enquiry text in, structured verdict out:

- `intent` — what the sender actually wants (9 categories)
- `qualified` — whether the business's own rules say yes
- `needs_human` — whether a person must see it before anything is sent
- `urgency`, `budget_signal`, extracted contact/company/services/budget/timeline
- `reasoning` and `summary` for the review queue
- `confidence`, so the queue can sort by what's least certain

Plus per-call cost: input/output tokens, cache reads, latency.

## What's deliberately not here

No reply drafting (phase 2) and no retrieval — the agent judges from the
business's rules alone. Keeping the first phase narrow means the eval harness
in phase 3 has something stable to grade.

## Open questions

- **Does `confidence` mean anything?** The eval reports mean confidence when
  right versus when wrong. If those converge, the field is decoration and the
  queue shouldn't sort by it. Needs a real run to find out.
- **Does the cache actually hit?** The system prompt may be under the model's
  minimum cacheable length. `cache_read_input_tokens` in the eval output answers
  this; if it's zero, the prompt needs to grow or caching should come out.
- **How much does effort matter here?** Classification is not a deep reasoning
  task. If `low` scores the same as `medium`, that's most of the per-enquiry
  cost gone — and a good post. (Anthropic-only; Gemini has no equivalent knob.)
- **How far does a free Flash-tier model get?** The whole project runs on
  Gemini's free tier. If it scores well on the golden set, that is the more
  interesting result than a frontier model scoring well — and it is the one
  worth writing up.

## First live run — 2026-12-18

`gemini-3.8-flash`, 12 cases, free tier. 12/12 passed. 8,176 input / 2,438
output tokens for the whole run. Median latency 20s, max 200s.

Answers to the open questions above:

**Confidence is calibrated, tentatively.** `g008` — the deliberately terse
"want to talk about a project, are you available?" — came back at 0.40 while
everything else sat between 0.95 and 1.00. The model does drop confidence on
genuine ambiguity rather than reporting a flat high number. Tentative because
`mean_confidence_when_wrong` is null: nothing failed, so there is no evidence
yet that confidence falls when the agent is actually wrong.

**Caching is not happening.** `cache_read_input_tokens` is 0 across every case.
Expected — nothing requests caching on the Gemini path — but it means the
~680-token system prompt is re-sent and re-billed per enquiry. Irrelevant while
the tier is free, and the first thing to fix if this ever runs on a paid plan.

**Latency is the binding constraint, not accuracy.** 20s median on a free tier
is survivable for a queue that a human reviews later; it would not be for
anything interactive.

## The real result: the eval is too easy

A 12/12 first run is not a win. A regression harness that everything passes
cannot detect a regression — it will keep reporting 100% while the prompt
quietly degrades, and the first sign of trouble will come from a real user.

The one case worth arguing about is `g012` (native iOS app, £60k, out of
scope). The agent marked it `needs_human`, the golden label says it should not.
Its reasoning: the work is out of scope, but it is turning away £60k from a
company in the target sector. That is arguably the correct call and the **label
is wrong** — "decline something big" is exactly the kind of judgment a business
owner would want to see.

So the next piece of work is the dataset, not the agent:

- Review the labels. `g012` likely flips to `needs_human: true`.
- Add cases that are genuinely hard: enquiries that straddle in-scope and
  out-of-scope work, a qualified lead with a budget stated in another currency,
  a forwarded thread where the real enquiry is buried in quoted replies, a
  partnership pitch that is also a real lead.
- Add adversarial cases: a sender who claims to be an existing client but is
  not, a subtler prompt injection than `g011`.

A set the agent scores 70-80% on is a useful instrument. A set it aces is
decoration.
