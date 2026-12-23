"""Run the classification eval against the golden dataset.

    python run_evals.py                              # configured provider
    python run_evals.py --model gemini-flash-latest  # pin a model
    python run_evals.py --provider anthropic --label opus-run

Writes a timestamped JSON result to results/ so runs can be diffed over time.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from app.agent.classify import classify  # noqa: E402
from app.providers.registry import available, get_provider  # noqa: E402
from app.sample_business import SAMPLE_PROFILE  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.schemas import Enquiry  # noqa: E402

from scorers import CaseResult, score_case, summarize  # noqa: E402

DATASETS_DIR = Path(__file__).parent / "datasets"
DEFAULT_DATASET = DATASETS_DIR / "enquiries.golden.jsonl"
RESULTS_DIR = Path(__file__).parent / "results"


def load_cases(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def run_case(case: dict, provider, model: str | None, effort: str | None) -> tuple[CaseResult, dict]:
    enquiry = Enquiry(
        id=case["id"], subject=case.get("subject"), body=case["body"], source="email"
    )
    record = classify(enquiry, SAMPLE_PROFILE, provider=provider, model=model, effort=effort)
    c = record.classification
    actual = {
        "intent": c.intent.value,
        "qualified": c.qualified,
        "needs_human": c.needs_human,
    }
    result = score_case(case["id"], case["expected"], actual, c.confidence, case.get("notes", ""))
    usage = {
        "input_tokens": record.input_tokens,
        "output_tokens": record.output_tokens,
        "cache_read_input_tokens": record.cache_read_input_tokens,
        "latency_ms": record.latency_ms,
    }
    return result, {"reasoning": c.reasoning, "summary": c.summary, "usage": usage}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Frontdesk classification eval.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_DATASET,
        help="JSONL case file. Use the holdout set to get an untuned number.",
    )
    parser.add_argument("--provider", default=None, choices=available())
    parser.add_argument("--model", default=None)
    parser.add_argument("--effort", default=None, choices=["low", "medium", "high", "xhigh", "max"])
    parser.add_argument("--label", default=None, help="Name this run in the results file.")
    parser.add_argument(
        "--concurrency",
        type=int,
        default=None,
        help="Defaults to what the provider says its rate limit tolerates.",
    )
    args = parser.parse_args()

    # Built once and shared: constructing per case would re-read credentials and,
    # on providers holding a connection pool, discard it every time.
    provider = get_provider(args.provider)
    concurrency = args.concurrency or provider.safe_concurrency
    model = args.model or get_settings().frontdesk_model or provider.default_model

    cases = load_cases(args.dataset)
    print(
        f"Running {len(cases)} cases from {args.dataset.name} on {provider.name}/{model} "
        f"(concurrency {concurrency})\n"
    )

    results: list[CaseResult] = []
    details: dict[str, dict] = {}
    failures: list[tuple[dict, Exception]] = []

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = {
            pool.submit(run_case, case, provider, model, args.effort): case for case in cases
        }
        # as_completed, not submission order: printing in order means one slow
        # case hides the progress of every case behind it, which looks identical
        # to the whole run being hung.
        for future in as_completed(futures):
            case = futures[future]
            try:
                result, detail = future.result()
            except Exception as exc:  # noqa: BLE001 - a crashed case is a result too
                failures.append((case, exc))
                print(f"  ERROR {case['id']}: {exc}")
                continue
            results.append(result)
            details[result.case_id] = detail
            mark = "pass" if result.passed else "FAIL"
            print(f"  {mark}  {result.case_id}  conf={result.confidence:.2f}")

    summary = summarize(results)
    print("\n--- Summary ---")
    for key, value in summary.items():
        if isinstance(value, float):
            print(f"{key:32} {value:.3f}")
        else:
            print(f"{key:32} {value}")
    if failures:
        print(f"{'errored_cases':32} {len(failures)}")

    failed = [r for r in results if not r.passed]
    if failed:
        print("\n--- Failures ---")
        for r in sorted(failed, key=lambda r: r.case_id):
            missed = [name for name, ok in r.checks.items() if not ok]
            print(f"\n{r.case_id}  missed: {', '.join(missed)}  conf={r.confidence:.2f}")
            print(f"  expected: {r.expected}")
            print(f"  actual:   {r.actual}")
            if r.notes:
                print(f"  why it matters: {r.notes}")
            print(f"  model said: {details[r.case_id]['reasoning']}")

    total_in = sum(d["usage"]["input_tokens"] for d in details.values())
    total_out = sum(d["usage"]["output_tokens"] for d in details.values())
    cached = sum(d["usage"]["cache_read_input_tokens"] for d in details.values())
    print(f"\ntokens: {total_in} in ({cached} cached) / {total_out} out")

    RESULTS_DIR.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    label = args.label or f"{args.dataset.stem}-{provider.name}-{model}"
    safe_label = "".join(c if c.isalnum() or c in "-_." else "-" for c in label)
    out_path = RESULTS_DIR / f"{stamp}-{safe_label}.json"
    out_path.write_text(
        json.dumps(
            {
                "label": label,
                "run_at": stamp,
                "dataset": args.dataset.name,
                "provider": provider.name,
                "model": model,
                "effort": args.effort,
                "summary": summary,
                "cases": [
                    {
                        "id": r.case_id,
                        "expected": r.expected,
                        "actual": r.actual,
                        "checks": r.checks,
                        "confidence": r.confidence,
                        **details[r.case_id],
                    }
                    for r in results
                ],
                "errors": [{"id": c["id"], "error": str(e)} for c, e in failures],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"wrote {out_path.relative_to(ROOT)}")

    return 1 if failed or failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
