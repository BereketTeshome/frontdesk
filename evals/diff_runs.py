"""Compare two eval runs case by case.

A score tells you almost nothing on its own. 13/22 to 17/22 could be four
genuine fixes, or six fixes and two new regressions hiding inside the total.
This prints the transitions, so a change is accountable per case.

    python diff_runs.py                    # the two most recent runs
    python diff_runs.py before.json after.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

RESULTS_DIR = Path(__file__).parent / "results"

METRICS = [
    "all_checks_passed",
    "intent_accuracy",
    "qualified_accuracy",
    "escalation_recall",
    "over_escalation_rate",
    "mean_confidence_when_right",
    "mean_confidence_when_wrong",
]


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def latest_two() -> tuple[Path, Path]:
    runs = sorted(RESULTS_DIR.glob("*.json"))
    if len(runs) < 2:
        raise SystemExit(f"Need two runs in {RESULTS_DIR}; found {len(runs)}.")
    return runs[-2], runs[-1]


def passed(case: dict[str, Any]) -> bool:
    return all(case["checks"].values())


def fmt(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.3f}"
    return "n/a" if value is None else str(value)


def main() -> int:
    parser = argparse.ArgumentParser(description="Diff two eval runs.")
    parser.add_argument("before", nargs="?", type=Path)
    parser.add_argument("after", nargs="?", type=Path)
    args = parser.parse_args()

    before_path, after_path = (
        (args.before, args.after) if args.before and args.after else latest_two()
    )
    before, after = load(before_path), load(after_path)

    print(f"before: {before_path.name}  ({before.get('provider')}/{before.get('model')})")
    print(f"after:  {after_path.name}  ({after.get('provider')}/{after.get('model')})")

    # A diff across different models or datasets is not a prompt experiment.
    # Say so rather than letting the reader assume one variable moved.
    if before.get("model") != after.get("model"):
        print("\n!! different models — this is not a like-for-like comparison")

    b_cases = {c["id"]: c for c in before["cases"]}
    a_cases = {c["id"]: c for c in after["cases"]}
    shared = sorted(set(b_cases) & set(a_cases))

    only_before = sorted(set(b_cases) - set(a_cases))
    only_after = sorted(set(a_cases) - set(b_cases))
    if only_before or only_after:
        print(f"\n!! case sets differ — before only: {only_before}, after only: {only_after}")

    fixed, broken, still_failing = [], [], []
    for case_id in shared:
        was, now = passed(b_cases[case_id]), passed(a_cases[case_id])
        if now and not was:
            fixed.append(case_id)
        elif was and not now:
            broken.append(case_id)
        elif not now:
            still_failing.append(case_id)

    print("\n--- Metrics ---")
    for key in METRICS:
        b_val, a_val = before["summary"].get(key), after["summary"].get(key)
        arrow = ""
        if isinstance(b_val, (int, float)) and isinstance(a_val, (int, float)):
            delta = a_val - b_val
            if abs(delta) > 1e-9:
                arrow = f"  ({delta:+.3f})"
        print(f"{key:32} {fmt(b_val):>8} -> {fmt(a_val):>8}{arrow}")

    print(f"\n--- Fixed ({len(fixed)}) ---")
    for case_id in fixed:
        print(f"  {case_id}  {a_cases[case_id]['summary']}")

    print(f"\n--- Newly broken ({len(broken)}) ---")
    if broken:
        for case_id in broken:
            case = a_cases[case_id]
            missed = [name for name, ok in case["checks"].items() if not ok]
            print(f"  {case_id}  missed: {', '.join(missed)}")
            print(f"     expected: {case['expected']}")
            print(f"     actual:   {case['actual']}")
            print(f"     said: {case['reasoning'][:160]}")
    else:
        print("  none")

    print(f"\n--- Still failing ({len(still_failing)}) ---")
    for case_id in still_failing:
        case = a_cases[case_id]
        missed = [name for name, ok in case["checks"].items() if not ok]
        print(f"  {case_id}  missed: {', '.join(missed)}")

    # A net gain that hides a regression is still a regression.
    print(
        f"\nnet: {len(fixed)} fixed, {len(broken)} broken, "
        f"{len(still_failing)} still failing"
    )
    return 1 if broken else 0


if __name__ == "__main__":
    raise SystemExit(main())
