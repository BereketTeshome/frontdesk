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

Authenticate once, either way:

```bash
ant auth login          # stores a profile the SDK reads automatically
```

or copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY`. Then:

```bash
cd api && .venv/Scripts/python -m uvicorn app.main:app --reload
```

Classify one enquiry from the command line:

```bash
cd api && .venv/Scripts/python -m app.agent.classify --file ../evals/datasets/samples/tyre_kicker.txt
```

Run the evals:

```bash
cd evals && python run_evals.py
```
