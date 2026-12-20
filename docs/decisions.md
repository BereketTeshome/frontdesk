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

## 2026-12-18 — The model layer is swappable, because the budget is zero

Constraint: no spend, no card. That rules out the Anthropic API for now, and
local models too — the dev machine is an i3 with 8GB of RAM, where anything
small enough to fit is too weak for the judgment this agent makes.

Gemini's free tier takes no card (~10 req/min, 1,500/day), which is far more
than a 12-case eval needs. But building directly against one vendor's free tier
would hardcode a temporary constraint into the design.

So providers sit behind one method: take a system prompt, a user message, and a
Pydantic model; return JSON matching it. Each provider converts to its own
schema dialect — Anthropic wants `additionalProperties: false` on every object
and rejects numeric constraints; Gemini wants no `$ref`, no
`additionalProperties`, and `nullable: true` instead of an `anyOf` with a null
branch. `app/agent/schema_tools.py` renders both from the same model, so the
schema stays single-source.

The side effect is better than the workaround: comparing models across vendors
is now `--provider gemini` versus `--provider anthropic` on the same golden set.

## 2026-12-18 — Providers declare their own safe concurrency

The eval runner used a fixed four workers. On a 10-req/min free tier that
trips the rate limit on nearly every run. Rather than hardcoding a lower
number, each provider publishes `safe_concurrency` and the runner defaults to
it. The rate limit is a property of the provider, so it belongs there.

## 2026-12-18 — Pin a versioned model ID, never `-latest`

`gemini-flash-latest` resolves to whatever Google currently considers newest.
That is fine for an app and wrong for an eval: when the alias moves, the
golden-set score changes and there is no way to tell whether the prompt
regressed or the model did. Runs are pinned to a versioned ID so a score change
has exactly one possible cause.

## 2026-12-18 — Free-tier latency, not accuracy, picks the model

Probed four free models on the same hard case (in-sector, 25k budget, but
WordPress is out of scope). All four answered correctly. Latency did not agree:

| Model | Latency |
| --- | --- |
| `gemini-3.5-flash-lite` | 2.1s |
| `gemini-3.8-flash` | 19.4s |
| `gemini-3.5-flash` | 108s |
| `gemini-4-hydrogen` | 362s |

The free tier queues larger models aggressively. At six minutes per enquiry a
12-case eval takes over half an hour, which kills the iterate-and-rerun loop
the eval harness exists to support. So `gemini-3.8-flash` is the default and
`gemini-3.5-flash-lite` is the fast pass for prompt iteration.

All four reported confidence between 0.95 and 1.00 on a case needing a scope
judgment. That is early evidence for the calibration worry in `phase-1.md`:
if confidence never drops, nothing downstream should sort by it.

## 2026-12-18 — Transport errors are provider errors

A slow model raised a raw `httpx.ReadTimeout` straight through the agent. On a
free tier that is a routine event, not an exceptional one. The provider now
retries timeouts and transport failures with backoff and reports them as
`ProviderError` with a next step. `gemini-4-hydrogen` only completed at all
because of this retry path. The HTTP behaviour is covered offline with
`httpx.MockTransport`, so the retry, rate-limit, 404 and blocked-content paths
are tested without touching the network.

## 2026-12-20 — Concurrency is not a rate limit

The first run of the 22-case set lost 8 cases to HTTP 429. `safe_concurrency: 2`
bounds how many requests are *in flight*, which is not the same as how many
start *per minute* — two fast workers finishing in 2s each will happily issue
60 requests a minute against a 10/min quota.

The provider now also paces request starts through a shared gate: every
request, retries included, is at least `MIN_REQUEST_INTERVAL` apart, serialized
across threads because the quota is per project rather than per worker. On 429
it prefers the `retryDelay` Gemini returns in its RetryInfo detail over blind
exponential backoff — the server knows the answer, so asking it beats guessing.

Both limits live on the provider, next to `safe_concurrency`, because both are
facts about the vendor rather than about the eval.

## 2026-12-20 — Print results as they finish, not in submission order

The runner collected futures in a dict and iterated it in submission order, so
it blocked on case 1 before printing case 2. When one case stalled in a retry
loop, a run with twenty finished cases behind it looked exactly like a run that
had hung on the first request — thirty minutes of silence with no way to tell
which. `as_completed` fixes it: every case reports the moment it lands.

A progress display that can be silent for two reasons is not a progress display.
