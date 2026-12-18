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
