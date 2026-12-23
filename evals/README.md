# Evals

The thing that separates "I can call an API" from "I can ship this".

## What's here

- `datasets/enquiries.golden.jsonl` — hand-labelled enquiries with the verdict
  a human would give. Each case carries a `notes` field saying what it tests,
  so a failure is legible without re-reading the enquiry.
- `scorers.py` — three independent checks per case. They stay separate on
  purpose: averaging them into one score hides the regression that matters.
- `run_evals.py` — runs the set, prints a summary and every failure, and writes
  a timestamped JSON result to `results/` for diffing across runs.

## The three checks

| Check | Passes when | Why it's scored this way |
| --- | --- | --- |
| `intent` | Exact match | Routing depends on it |
| `qualified` | Exact match | The business decision |
| `escalation` | Expected escalation actually escalated | Asymmetric: over-escalating costs a human a glance, under-escalating loses a client |

`over_escalation_rate` is reported but not a pass condition — it's the cost side
of that asymmetry, and it's the number to watch when tightening escalation.

`mean_confidence_when_right` vs `mean_confidence_when_wrong` is the calibration
check. If those two converge, the model's confidence score is decoration and
nothing downstream should gate on it.

## Running

```bash
python run_evals.py
python run_evals.py --effort low --label cheap-pass
python run_evals.py --model claude-sonnet-5 --label sonnet-baseline
```

Exit code is non-zero if any case fails, so this can gate a deploy.

## Adding cases

Add a line to the JSONL. Every case needs `expected` and a `notes` field
explaining what it's probing. The set is meant to grow from real failures —
when the agent gets something wrong in the demo, that enquiry becomes a case.

## The holdout set

`datasets/enquiries.holdout.jsonl` — 15 cases, scored once.

The golden set can no longer measure the agent. Four prompt changes were written
against its failures, so a score on it reports how well the prompt was fitted to
22 known cases. The holdout exists to produce one number that was not tuned
toward.

Rules for it:

- **Labels are committed before the first run.** Check the git history: the
  dataset commit precedes the result commit. A label revised after seeing the
  output is not a holdout, it is a second training set.
- **Score once.** Repeated runs with fixes in between make it a training set by
  increments, however principled each fix seems.
- **Fixing a defect the holdout reveals is fine. Iterating against the score is
  not.** The distinction is whether you could justify the change without
  reference to the test: "my `spam` definition said automated, which is wrong"
  stands on its own. "I changed the wording until h010 passed" does not. If a
  change cannot be defended without naming a case, it is tuning.
- **The score is permanent once run.** A rule change that would reclassify a
  past case does not retroactively improve that run. Record the disagreement and
  apply the new rule to the next dataset.

What it probes, deliberately chosen as ground the prompt does not cover:
boundary values (a deadline of exactly four weeks, a budget of exactly the
minimum), surface wording that contradicts substance in both directions, a
budget in dollars, a budget range straddling the minimum, a referral that names
a past client, an out-of-office auto-reply, a recruiter selling a service, and
an existing client proposing genuinely new work.

```bash
python run_evals.py --dataset datasets/enquiries.holdout.jsonl --label holdout-1
```

**Known limitation.** These cases were written by the same author as the prompt,
which is a weaker guarantee than a blind set. The strongest version is real
enquiries labelled by the business owner. Treat the number as indicative, not
as an accuracy claim.

## Why the result files are committed

`results/` holds every run, including the ones that went backwards. They are the
evidence behind every number quoted in the README and the docs, and they let
anyone check a claim rather than take it on trust. `diff_runs.py` reads them, and
`build_demo_data.py` builds the review queue from them — so the public demo shows
output that can be traced to a specific timestamped run.

Keeping only the good runs would make the directory a highlight reel.
