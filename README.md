# Frontdesk

**An inbound enquiry agent for small service businesses — built in public, measured honestly.**

### [→ Open the review queue](https://frontdesk-bay.vercel.app)

Every enquiry, verdict, draft and citation in that demo is real output recorded
during an eval run, traceable to a timestamped file in
[`evals/results/`](evals/results). The failures are left in.

A business connects its inbox. Frontdesk reads every enquiry, decides whether
it's work the business would take on, drafts a reply grounded in the business's
own documents, and escalates what needs a person. Every reply is reviewed
before it goes out.

Most inbound to a small agency isn't a real lead. Sorting it by hand is slow and
inconsistent, and the genuine enquiries go cold waiting in the queue. Frontdesk
does the triage pass so a human only sees what's worth their time.

---

## The part worth reading

Anyone can wire up an LLM and get plausible output. The hard part is knowing
whether it works. This repo is mostly about that question.

**Triage, on 15 cases it had never seen and was never tuned against:**

| | |
| --- | --- |
| Overall | **12/15 (80%)** |
| Escalation recall | **1.000** — every enquiry needing a human got one |
| Over-escalation | 0.133 — recall isn't bought by escalating everything |
| Confidence calibration | 0.944 when right, 0.897 when wrong |

The labels were committed to git *before* the run (`cad4438`, which precedes
the result commit), so they couldn't drift to match the output. It was scored once and never tuned
against.

**What the three failures were, which matters more than the score:**

- One was my own definition. `spam` was defined as "bulk, **automated**, or
  fraudulent" — which makes every out-of-office reply spam. The agent applied my
  definition correctly; the definition was wrong.
- One was my own label, caught by a rule I wrote afterwards. The agent's answer
  was better than my expectation. The score still stands at 12/15 — relabelling
  after seeing output is the one thing that makes a holdout worthless.
- One was a genuine agent error: it inferred a budget from a company's fleet
  size, which the rules explicitly don't allow.

No lead was lost in any of them. Each either escalated to a human or correctly
declined.

### Things that went wrong on the way

Written up properly in [`docs/`](docs/). The short version:

- **A perfect score is a broken instrument.** The first eval passed 12/12 on day
  one. A suite everything passes can't detect a regression — it keeps printing
  100% while the prompt quietly degrades.
- **The confidence score was anti-correlated with correctness.** The agent was
  *more* confident when wrong (0.961) than when right (0.934). Anything that
  gated on that field would have routed its most confident mistakes straight
  past review.
- **Most failures were schema defects, not prompt problems.** Two intent
  categories overlapped by definition — a current client with a broken system
  satisfied both — so the model had no principled way to choose. Deleting one
  category and defining the rest moved five cases, breaking nothing. The two
  rounds of prompt tuning before it netted four and broke three on the way.
- **Fixing one failure caused a worse one.** Forbidding the drafter from saying
  "our documents don't cover that" removed its only way to express *I haven't
  been told* — so it invented a company policy and declined a live prospect with
  it. Removing a behaviour without replacing the need behind it relocates the
  failure.

---

## How grounding is checked

Drafted replies cite the document behind every factual claim. The usual way to
measure hallucination is to ask a second model whether the first one made
something up, which swaps a question you can't answer for an opinion you can't
check. Two properties are decidable in plain Python:

1. **Every citation names a real document.** The id exists or it doesn't.
2. **Every figure in the reply appears in the documents or the enquiry.** Pull
   numbers from the draft, pull them from the sources, diff the sets.

`7,500` when the documents say `6,000` is caught by a regex and a set
difference. Number-words normalise both ways, so "2 weeks" against "two weeks"
isn't flagged, and quoting the sender's own budget back counts as supported.

This doesn't prove a reply is true. It catches the failure that costs money: a
specific, confident, invented number sent to a prospect.

**Its limit, found the hard way:** a draft can pass every check and still be
unsendable. One told a prospect the business's "documents do not cover warranty
periods" — grounded, cited, nothing invented, and categorically wrong. Tone is
not decidable in code.

---

## Status

| Phase | State |
| --- | --- |
| 1 — Triage and qualification | Done. 22-case golden set, 15-case holdout scored once |
| 2 — Grounded reply drafting | Working. 10-case eval, six deterministic checks |
| 3 — Eval harness | Done, and used throughout rather than bolted on |
| 4 — Review queue UI + deploy | [Live](https://frontdesk-bay.vercel.app). Static export, no backend, no cold start |

**Known gaps, stated rather than hidden:**

- The drafting set is 10 cases. One case is ten percentage points, so it can't
  resolve a real regression from a coin flip. It needs to be ~3x bigger.
- There's no drafting holdout yet, so the drafting numbers are tuned numbers.
- Tone beyond a leak-phrase list has no check guarding it.
- The holdout was written by the same person who wrote the prompt. Weaker than a
  blind set; real enquiries labelled by an actual business owner would be better.

---

## Running it

```bash
cd api && python -m venv .venv && .venv/Scripts/pip install -e ".[dev]"
```

Get a free Gemini API key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey)
— no credit card. Copy `.env.example` to `.env` and set `GEMINI_API_KEY`.

Find which models your key can call, and pin one in `.env`:

```bash
cd api && .venv/Scripts/python -m app.providers.gemini --list-models
```

Triage one enquiry, then draft a grounded reply to it:

```bash
cd api && .venv/Scripts/python -m app.agent.draft --file ../evals/datasets/samples/qualified_lead.txt
```

Run the evals:

```bash
cd evals && ../api/.venv/Scripts/python run_evals.py        # triage
cd evals && ../api/.venv/Scripts/python run_draft_evals.py  # drafting
```

Or serve the API:

```bash
cd api && .venv/Scripts/python -m uvicorn app.main:app --reload
```

`POST /enquiries/triage-and-draft` returns the verdict, the draft, its citations,
and the grounding audit.

---

## Design

Python/FastAPI, Pydantic throughout, 49 tests — all offline, none hitting a
network. Next.js review queue, deployed as a static export.

| Path | What's in it |
| --- | --- |
| `api/app/agent/` | Triage, drafting, grounding verification, prompts |
| `api/app/providers/` | Provider interface and implementations |
| `evals/` | Datasets, scorers, runners, run differ |
| `docs/` | Every non-obvious decision, with the reasoning |

**The model is swappable.** A provider takes a system prompt, a user message,
and a Pydantic model, and returns JSON matching it — converting to its own
schema dialect on the way, since Anthropic wants `additionalProperties: false`
on every object and Gemini wants `nullable` and no `$ref`. The agent never knows
which vendor answered.

| Provider | Cost | Notes |
| --- | --- | --- |
| `gemini` | Free tier, no card | Default. ~10 req/min, 1,500/day |
| `anthropic` | Paid | `pip install -e ".[anthropic]"` first |

That makes cross-model comparison an ordinary eval run:

```bash
python run_evals.py --provider gemini --label gemini-baseline
python run_evals.py --provider anthropic --label opus-comparison
```

**No retrieval.** Phase 2 was meant to be "retrieval + drafting". The business's
entire knowledge base is seven documents, ~830 tokens — 0.08% of the context
window. Retrieval there adds a failure mode (the right document not being
retrieved) to save tokens that cost nothing. The drafter takes a
`list[KnowledgeDoc]`, so swapping "all of them" for "the relevant ones" is a
one-line change when a business actually has hundreds. Building RAG here would
have been resume-driven development.

**The review queue reads recorded output, not a live API.** It ships as a
static export with no server behind it, which is why the demo is free to host,
loads instantly, and has no cold start in front of a visitor. Everything shown
can be traced to a specific run in `evals/results/`. Rebuild it after a new run
with `python evals/build_demo_data.py`.

**Built entirely on free API tiers.** Total spend to date: £0.

---

## Where the reasoning lives

- [`docs/decisions.md`](docs/decisions.md) — every non-obvious call and why
- [`docs/phase-1.md`](docs/phase-1.md) — triage results, run by run, including
  the ones that went backwards
- [`evals/README.md`](evals/README.md) — how the harness works and the rules the
  holdout is kept under
