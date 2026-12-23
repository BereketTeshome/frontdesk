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

## 2026-12-23 — No retrieval, because the corpus does not need it

Phase 2 is "retrieval + drafting", and the retrieval half turned out to be
unnecessary. The business's entire knowledge base is seven documents, 3,318
characters, roughly 830 tokens — 0.08 per cent of the model's context window.

Building retrieval over that would add a failure mode (the right document not
being retrieved) and a dependency, in exchange for saving tokens that cost
nothing. The whole base goes in the prompt.

This stops being true when the base no longer fits comfortably, or when per-
request cost starts to matter — a business with hundreds of documents, or a
paid plan where 830 tokens on every enquiry is real money. At that point
retrieval earns its place. The drafter takes `list[KnowledgeDoc]`, so swapping
"all of them" for "the relevant ones" is a change at one call site.

Writing RAG here would have been resume-driven development.

## 2026-12-23 — Grounding is checked in code, not by a second model

The usual way to measure hallucination is to ask another model whether the first
one made something up. That replaces a question you cannot answer with an
opinion you cannot check, and it costs a second call per draft.

Two properties are decidable in plain Python:

1. **Every citation names a real document.** The draft returns `claims`, each
   with a `source_doc_id`. The id either exists or it does not.
2. **Every figure in the reply appears in the documents or the enquiry.** Pull
   the numbers out of the draft body, pull them out of the sources, and diff.

Neither proves the reply is true. Together they catch the failure that costs
money: a specific, confident, invented number sent to a prospect. `7,500` when
the documents say `6,000` is caught by a regex and a set difference.

Number-words are normalised in both directions, so a reply saying "2 weeks"
against a document saying "two weeks" is not reported as invented. The sender's
own figures count as supported — quoting their budget back is correct.

## 2026-12-23 — Grounded and sendable are different properties

The first real draft against an enquiry with four unanswerable questions scored
`grounded`, deferred all four correctly, invented no figures, and set
confidence to 0.3. It was also unsendable: it quoted the sender's four questions
back at her as a numbered list, as though asking her her own questions.

Every deterministic check passed. The reply was still wrong.

This is the honest limit of the measurement. Grounding is necessary and not
sufficient, and the remaining quality dimensions — tone, structure, whether a
human would actually press send — are not decidable in code. The phase 2 eval
needs a labelled dataset for those, the same way phase 1 did. Until it exists,
prompt changes to drafting are guesses, and the fix for the echoed questions was
made on exactly that basis.

## 2026-12-23 — The drafting rubric caught what grounding missed

The drafting eval scored 10/10 on its first run. Reading the drafts found two I
would not send, which is the phase 1 lesson one level up: the rubric was not
wrong, it was incomplete, and only reading the output revealed that.

One of the two turned out to be decidable after all. A draft told a prospect
"as our documents do not cover warranty periods after launch" — a business does
not tell a customer it has documents. That became a sixth check, `no_leak`, a
phrase list derived from an observed failure rather than an imagined one.

The other — a decline that greeted nobody and recited the entire out-of-scope
list at someone who only asked about WordPress — is not decidable. It was fixed
in the prompt with no check guarding it, so a future change can reintroduce it
silently. Naming the gap is the best available option.

## 2026-12-23 — Closing the leak caused fabrication

Forbidding the agent from mentioning its documents made the next run worse, not
better. On the warranty enquiry it produced:

> "we do not take on work where warranty terms are a requirement we can meet in
> that manner, so we will not be able to take on your portal build"

There is no such policy. Denied the vocabulary for "I have not been told", the
agent invented a business rule and used it to reject a near-commissioned build.
It set `send_after_review` with high confidence, so it would have gone out.

**This passed the grounding check.** No figure was fabricated — a *policy* was.
Grounding as built verifies numbers and citations, and a sentence can be
entirely free of numbers and still be an invention. That is a real limit of the
instrument, not a bug in it.

The `defers` check caught it, which is the argument for several narrow checks
over one broad one: the dimension that failed was not the dimension that was
supposed to be load-bearing.

The prompt now says explicitly that not knowing something is never a reason to
decline — "I have not been told" must become "I will confirm", never "we do not
do that". The general lesson is that removing a behaviour without supplying a
replacement for the need behind it relocates the failure rather than fixing it.
