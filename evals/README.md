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
