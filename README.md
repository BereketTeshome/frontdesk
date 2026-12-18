# Frontdesk

An inbound enquiry agent for small service businesses.

A business connects their inbox or contact form. Frontdesk reads every enquiry,
qualifies it against the business's own rules, answers what it can from the
business's documents, drafts a reply, and escalates what needs a human.

## Why this exists

Most inbound enquiries to a small agency or consultancy are not real leads.
Sorting them by hand is slow and inconsistent, and the real ones go cold while
they sit in a queue. Frontdesk does the triage pass so a human only sees what's
worth their time — with the agent's reasoning visible, and a human approving
every reply that goes out.

## Status

Phase 1 — ingest and classify. Raw enquiry text in, structured qualification out.

- [x] Phase 1 — Ingest + classify
- [ ] Phase 2 — Retrieval + reply drafting grounded in the business's docs
- [ ] Phase 3 — Eval harness: golden set, scoring, regression runs
- [ ] Phase 4 — Review queue UI + live deploy

## Layout

| Path | What's in it |
| --- | --- |
| `api/` | Python / FastAPI service — the agent, schemas, HTTP surface |
| `evals/` | Golden dataset, scorers, and the eval runner |
| `web/` | Next.js review queue (phase 4) |
| `docs/` | Design notes and decisions |

## Running it

```bash
cd api && python -m venv .venv && .venv/Scripts/pip install -e ".[dev]"
```

Get a free Gemini API key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey)
— no credit card. Copy `.env.example` to `.env` and set `GEMINI_API_KEY`.

Check which models your key can call, and pin one in `.env`:

```bash
cd api && .venv/Scripts/python -m app.providers.gemini --list-models
```

Then run the API:

```bash
cd api && .venv/Scripts/python -m uvicorn app.main:app --reload
```

Classify one enquiry from the command line:

```bash
cd api && .venv/Scripts/python -m app.agent.classify --file ../evals/datasets/samples/tyre_kicker.txt
```

Run the evals:

```bash
cd evals && ../api/.venv/Scripts/python run_evals.py
```

## Providers

The agent does not know which vendor answers it. A provider takes a system
prompt, a user message, and a Pydantic model, and returns JSON matching it —
converting to its own schema dialect on the way, since Anthropic wants
`additionalProperties: false` and Gemini wants `nullable`.

| Provider | Cost | Notes |
| --- | --- | --- |
| `gemini` | Free tier, no card | Default. ~10 req/min, 1,500/day |
| `anthropic` | Paid | `pip install -e ".[anthropic]"` first |

Swapping is one flag, which makes cross-model comparison a normal eval run:

```bash
python run_evals.py --provider gemini --label gemini-baseline
python run_evals.py --provider anthropic --label opus-comparison
```
