"""Assemble the review queue's data from real recorded runs.

The queue is a static site: it reads agent output captured during eval runs
rather than calling a live API. That keeps the public demo free to host and
instant to load, and — more importantly — everything a visitor sees is output
the agent actually produced, timestamped and traceable to a result file. Mocked
screenshots would be easier and would prove nothing.

    python build_demo_data.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from app.sample_business import SAMPLE_PROFILE  # noqa: E402
from app.sample_knowledge import SAMPLE_KNOWLEDGE  # noqa: E402

RESULTS = Path(__file__).parent / "results"
DATASET = Path(__file__).parent / "datasets" / "drafts.golden.jsonl"
OUT = ROOT / "web" / "public" / "demo-data.json"


def latest(pattern: str) -> Path:
    matches = sorted(RESULTS.glob(pattern))
    if not matches:
        raise SystemExit(f"No results matching {pattern!r}. Run the evals first.")
    return matches[-1]


def main() -> int:
    run_path = latest("*drafts-*.json")
    run = json.loads(run_path.read_text(encoding="utf-8"))
    cases = {
        json.loads(line)["id"]: json.loads(line)
        for line in DATASET.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }

    items = []
    for case_result in run["cases"]:
        case = cases.get(case_result["id"])
        if case is None:
            continue
        detail = case_result["detail"]
        items.append(
            {
                "id": case_result["id"],
                "subject": case.get("subject") or "(no subject)",
                "body": case["body"],
                "triage": case["triage"],
                "draft": {
                    "body": case_result["body"],
                    "claims": case_result["claims"],
                    "openQuestions": case_result["open_questions"],
                    "action": detail["action"],
                    "confidence": detail["confidence"],
                },
                "grounding": {
                    "ok": case_result["checks"]["grounded"],
                    "detail": detail["grounding"],
                    "leaked": detail.get("leaked", []),
                },
                # Whether this case met every expectation in the eval. Shown so a
                # visitor can see the failures too, not a curated highlight reel.
                "evalPassed": all(case_result["checks"].values()),
                "evalChecks": case_result["checks"],
                "latencyMs": case_result["usage"]["latency_ms"],
            }
        )

    items.sort(key=lambda i: (i["draft"]["action"] != "needs_human_rewrite", i["id"]))

    payload = {
        "generatedFrom": run_path.name,
        "model": f'{run["provider"]}/{run["model"]}',
        "business": {
            "name": SAMPLE_PROFILE.name,
            "whatWeDo": SAMPLE_PROFILE.what_we_do,
            "minimumEngagement": SAMPLE_PROFILE.minimum_engagement,
            "services": SAMPLE_PROFILE.services,
            "outOfScope": SAMPLE_PROFILE.out_of_scope,
            "escalateWhen": SAMPLE_PROFILE.escalate_when,
        },
        "knowledge": [
            {"id": d.id, "title": d.title, "text": d.text} for d in SAMPLE_KNOWLEDGE
        ],
        "summary": run["summary"],
        "items": items,
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    passed = sum(i["evalPassed"] for i in items)
    print(f"wrote {OUT.relative_to(ROOT)}")
    print(f"  {len(items)} enquiries from {run_path.name}")
    print(f"  {passed}/{len(items)} passed every eval check")
    print(f"  {len(payload['knowledge'])} knowledge documents")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
