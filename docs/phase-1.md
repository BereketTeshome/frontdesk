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

## Harder set, first run — 2026-12-20

22 cases on `gemini-3.5-flash-lite`. **13 passed, 9 failed.**

| Metric | Value |
| --- | --- |
| intent accuracy | 0.864 |
| qualified accuracy | 0.773 |
| escalation recall | 0.750 |
| over-escalation rate | 0.227 |
| mean confidence when right | 0.934 |
| mean confidence when wrong | **0.961** |

Not a like-for-like comparison with the 12/12 baseline: the dataset got harder
*and* the model changed (`gemini-3.8-flash` was heavily throttled, so this ran on
flash-lite). Two variables moved, so this is not evidence the agent regressed.
It is evidence the instrument now works.

### Correction: confidence is not calibrated

The first run suggested confidence tracked correctness. With enough failures to
measure against, it does not. The agent is **more confident when it is wrong**
(0.961) than when it is right (0.934). Three of its worst calls — `g012`, `g018`,
`g020` — came back at 1.00.

So nothing downstream may sort, filter, or auto-send on this field. It is a
display value at best. Treating it as a gate would route the agent's most
confident mistakes straight past review.

### The dominant failure: `qualified` and `needs_human` collapse into one

Seven of nine failures share a root cause. The agent reasons that because an
enquiry needs a human, it must not be qualified. Its own words on `g009`:

> "it triggers an escalation rule because the stated deadline ... is under the
> four-week minimum, and therefore it is not qualified"

The rules say no such thing. Same pattern on `g018` (a GBP 80-110k council tender,
fully in scope, marked unqualified because tenders escalate) and `g013` (a 30k
portal rejected because a 4k WordPress extra rode along with it).

This is the exact distinction the schema was built to keep apart. The schema
holds it; the prompt does not defend it.

### A second failure worth naming: invented rules

On `g017` the agent declined a 50k subcontract because "Northgate does not take
on subcontracting, white-label, or agency-partnership work." The business profile
says nothing of the kind. It did not misread a rule — it manufactured one, and
reported 0.90 confidence while doing it.

### Two failures are arguably bad labels, not bad answers

`g006` (vendor pitch vs partnership) and `g020` (support request vs new project)
are intent-only misses where the actual verdict was correct. Both labels are
defensible either way. Worth revisiting before treating them as regressions.

### Next

1. Rewrite the prompt so `qualified` and `needs_human` are explicitly independent,
   with a worked example of a qualified-but-escalated enquiry.
2. Tell the agent that the rules listed are exhaustive — it may not infer new ones.
3. Re-run the same 22 cases and diff. That diff is the point of having the harness.

## Prompt iteration, three runs — 2026-12-23

All on `gemini-3.5-flash-lite`, same 22 cases. Only the prompt changed.

| Run | pass | intent | qualified | esc. recall | over-esc. | conf right | conf wrong |
| --- | --- | --- | --- | --- | --- | --- | --- |
| baseline | 13 | 0.864 | 0.773 | 0.750 | 0.227 | 0.934 | 0.961 |
| prompt v2 | 17 | 0.864 | 0.909 | 1.000 | 0.273 | 0.943 | 0.880 |
| prompt v3 | 17 | 0.818 | 0.955 | 1.000 | 0.409 | 0.925 | 0.950 |

**v2 was the real win.** Stating `qualified` and `needs_human` as independent,
declaring the rule set exhaustive, and judging budget on total value moved four
cases and took escalation recall to 1.000.

**v3 is a wash, and may be noise.** It fixed `g008` and broke `g007`, left the
score identical, improved qualified accuracy, and made over-escalation and
calibration worse. On 22 cases a one-case swing is 4.5 percentage points, and
the model is not deterministic even at temperature 0. **This experiment cannot
resolve a difference this small.** Treating v3 as better or worse than v2 on a
single run each would be reading tea leaves.

To decide between them the harness needs repeat runs per configuration and a
variance figure, or a materially bigger dataset. Until then, v2 and v3 are tied.

### What is actually left

In the latest run: **one wrong business verdict out of 22**, and zero missed
escalations. Four of the five failures are intent-only — the agent reached the
right decision and filed it under the wrong label:

| case | expected | got |
| --- | --- | --- |
| g006 | vendor_pitch | partnership |
| g007 | existing_client | support_request |
| g017 | new_project | partnership |
| g020 | new_project | support_request |

Every one of those pairs is genuinely ambiguous, and the reason is visible in
the prompt: **the `Intent` enum is passed to the model as nine bare names with
no definitions.** The schema says `vendor_pitch` and `partnership` are different
without saying how. The agent is not guessing badly; it is guessing because
nothing told it where the boundary sits.

So the next fix is not more prompt tuning. It is defining the categories — and
deciding whether some of them should exist at all, since `support_request` and
`existing_client` overlap by construction for any enquiry from a current client
with a problem.

## Defining the schema, not tuning the prompt — 2026-12-23

| Run | pass | intent | qualified | esc. recall | over-esc. |
| --- | --- | --- | --- | --- | --- |
| baseline | 13 | 0.864 | 0.773 | 0.750 | 0.227 |
| prompt v2 | 17 | 0.864 | 0.909 | 1.000 | 0.273 |
| prompt v3 | 17 | 0.818 | 0.955 | 1.000 | 0.409 |
| intents defined | 21 | 1.000 | 0.955 | 1.000 | 0.318 |
| qualified defined | **22** | 1.000 | 1.000 | 1.000 | 0.318 |

Two changes moved five cases, and neither was prompt tuning:

**Deleted a category.** `support_request` and `existing_client` sorted on
different axes - one on what the sender wants, the other on who they are - so a
current client with a broken dashboard satisfied both and the model had no
principled way to choose. No golden case ever expected `support_request`; it
existed only as a wrong answer the agent could reach for. Removing it fixed two
cases.

**Defined the remaining eight**, with two tie-breakers: which way the money
moves (`new_project` if the business gets paid, `vendor_pitch` if it pays), and
a claimed relationship outranking everything else. That fixed the other two.

**Defined `qualified` for enquiries that propose no work.** `g016` was not a
model error. A status chase offers nothing to qualify, the field had no stated
meaning in that case, and the model filled the gap on its own. Saying so
explicitly fixed it with no regression.

### 22/22 is not a generalisation estimate

Four consecutive prompt changes were each written against failures in **this**
dataset. The agent has now effectively seen the test. A score produced that way
measures how well the prompt was fitted to 22 known cases, not how the agent
will behave on an enquiry nobody has labelled.

What this run does support: the schema defects were real, and fixing them did
not break anything that previously worked - zero regressions across the last two
changes.

What it does not support: any claim about accuracy on live traffic.

**The next dataset must be a holdout** - written without looking at the prompt,
scored once, never tuned against. Until that exists, 22/22 is a statement about
the harness, not about the agent.

### Smaller notes

- `mean_confidence_when_wrong` is now null because nothing fails. The
  anti-calibration finding from the baseline run is therefore unresolved, not
  fixed - with zero failures there is nothing to measure against.
- Over-escalation sits at 0.318: seven enquiries routed to a human that did not
  need one. That is the deliberate cost of escalation recall at 1.000, but it is
  the number to watch if a queue ever gets noisy.
- Prompt growth has roughly doubled input tokens per case (15.3k to 38.7k per
  run). Free tier, so no cost - but it is the first thing to measure if this
  ever runs on a paid plan, alongside caching that stable prefix.

## Holdout, scored once — 2026-12-23

15 unseen cases, `gemini-3.5-flash-lite`, labels committed in `cad4438` before
the run.

| Metric | Golden (tuned) | Holdout (untuned) |
| --- | --- | --- |
| passed | 22/22 | **12/15 (0.80)** |
| intent accuracy | 1.000 | 0.933 |
| qualified accuracy | 1.000 | 0.867 |
| escalation recall | 1.000 | **1.000** |
| over-escalation rate | 0.318 | **0.133** |
| confidence when right | 0.930 | 0.944 |
| confidence when wrong | n/a | 0.897 |

80% on unseen cases against 100% on tuned ones is roughly the gap worth
expecting, and it is the first number here that means anything.

Two results carried over intact rather than being artefacts of tuning:
**escalation recall stayed at 1.000** — every enquiry that needed a human got
one — and **over-escalation more than halved**, so the recall is not being
bought by escalating everything. Both boundary cases passed: exactly four weeks
did not trigger the under-four-weeks rule, and a budget of exactly the minimum
qualified.

Confidence is also correctly ordered for the first time with enough failures to
measure: 0.944 when right against 0.897 when wrong. Three failures is still a
thin basis, but it is no longer inverted.

### h010 — my definition was wrong, not the agent

An out-of-office auto-reply was classified `spam`; the label said `other`. The
agent's reasoning was exactly right: "an automatic out-of-office reply ... rather
than a genuine enquiry."

The defect is mine. The prompt defines `spam` as "bulk, **automated**, or
fraudulent, with no genuine interest in this business." An out-of-office reply is
literally automated. The agent applied my definition correctly and my definition
was wrong — `spam` should describe unsolicited commercial or fraudulent mail,
and automation is not what distinguishes it.

### h003 and h009 — the same rule applied in opposite directions

Both turn on budget uncertainty, and the agent went opposite ways:

- `h003`, a range of 10,000-20,000 straddling the minimum: it declined to
  qualify, reasoning the budget "could fall below the minimum."
- `h009`, 1,200 vehicles and no budget stated at all: it qualified, reasoning
  "the scale strongly implies a budget well above our minimum."

In `h003` it treated uncertainty as disqualifying. In `h009` it inferred a budget
from company size — precisely the inference "silence is not evidence" forbids.
The rule is not being applied consistently, and the prompt is the reason: it says
qualification needs positive evidence without saying whether an inference from
scale counts as evidence.

`h003`'s label is also genuinely contestable. The agent's conservatism is
defensible, and it escalated, so a human sees the enquiry either way.

### What did not happen in any failure

No lead was lost. All three failures either escalated to a human or declined
work that should be declined. The business-visible outcome was acceptable in
every case, even where the fields disagreed with the labels.

### Next, in order

1. Fix the `spam` definition — a clear defect, found by the holdout doing its job.
2. Decide whether inference from scale counts as budget evidence, and say so.
   Pick a direction deliberately rather than leaving the agent to improvise.
3. **Do not re-run this holdout.** It has been scored. Fixes get validated on the
   golden set for regressions and on a *new* holdout for generalisation.

## Acting on the holdout — 2026-12-23

Two defects fixed, both defensible without naming a case.

**`spam` no longer means automated.** The definition read "bulk, automated, or
fraudulent", which makes every out-of-office reply spam. It now turns on
unsolicited commercial or deceptive content, and `other` explicitly covers
auto-replies, bounces, receipts and misdirected mail — the things an inbox
contains that are not enquiries.

**Budget evidence has a stated direction.** The prompt required positive
evidence without saying whether an inference counts, so the agent improvised in
both directions within one run. The rule is now: where an enquiry proposes a
specific project, qualification needs a *stated* budget clearing the minimum. A
straddling range does not clear it. A figure inferred from fleet size or
headcount is not a stated budget. In-scope work with an unknown budget is
`qualified: false` plus `needs_human: true` — worth having, decided by a person,
not by guessing a number on the business's behalf.

### This rule disagrees with one of my own holdout labels

Under it, `h003` (a 10,000-20,000 range) should be `qualified: false`, which is
what the agent answered and the opposite of what I labelled. The agent was right
and my label was wrong.

**The holdout score stays at 12/15.** Relabelling after seeing the output is the
one thing that would make the number worthless, and a rule written afterwards
does not retroactively improve a run. The disagreement is recorded here; the new
rule applies to the next dataset.

By the same rule `h009` is confirmed as a genuine agent error: it inferred a
budget from a 1,200-vehicle fleet, which is now explicitly not evidence.

### A regression, caught by the golden set

The first fix broke `g002`: an 800-pound brochure-site enquiry moved from
`new_project` to `pricing_question`. The business verdict never changed —
declined, no human — so only the label moved, but the cause was real. My
`pricing_question` definition said "no specific brief attached yet" while the
new budget clause opened with "asks what something costs", and `g002` does both.
The definitions contradicted each other and the agent picked one.

Now the brief decides: an enquiry that describes work it wants done is
`new_project` even when it also asks about price, and the budget clause is
marked as being about qualification rather than intent.

This is what the regression suite is for. The fix was correct and still had a
side effect, and nothing about the holdout result would have revealed it.

### Stopping: the golden set is exhausted as a tuning instrument

The `pricing_question` fix worked — intent accuracy back to 1.000, `g002`
correct. In the same run `g015` broke: the forwarded thread, previously passing,
came back `qualified: false` with the reasoning that it "was forwarded
internally rather than sent to us directly by the prospective client."

Two consecutive runs at 21/22, each with a *different* case failing. That is the
resolution limit documented earlier arriving in practice: on 22 cases one case is
4.5 points, the model is not deterministic, and a single-case flip between runs
carries no information. Continuing to fix and re-run from here is chasing noise,
and each cycle risks a real regression to buy an imaginary gain.

Two things make stopping the right call rather than a surrender:

- **The business-visible outcome was safe in both failures.** `g002` was declined
  either way. `g015` was escalated to a human with confidence 0.75 — the agent
  was unsure and said so, which is the behaviour the design asks for. No lead was
  lost.
- **Confidence is now correctly ordered**: 0.940 when right, 0.750 when wrong.
  The anti-calibration from the baseline run is gone, measured on a real failure
  rather than on an absence of them.

`g015` does raise a genuine question the rules never answer: is an internally
forwarded thread an enquiry to this business at all? That is a real design
decision, not a prompt bug. It belongs in the next holdout as a labelled case,
decided deliberately — not patched in now against a test the agent has already
seen.

**Phase 1 is done.** The remaining work is phase 2, not more prompt tuning.
