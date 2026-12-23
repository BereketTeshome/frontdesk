"""Run the drafting eval.

    python run_draft_evals.py
    python run_draft_evals.py --model gemini-3.8-flash --label bigger-model

Each case supplies its own triage verdict rather than calling the classifier,
so a triage regression cannot show up here as a drafting failure.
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

from app.agent.draft import draft_reply  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.providers.registry import available, get_provider  # noqa: E402
from app.sample_knowledge import SAMPLE_KNOWLEDGE  # noqa: E402
from app.schemas import Classification, Enquiry, ExtractedDetails  # noqa: E402

from draft_scorers import DraftCaseResult, score_draft, summarize_drafts  # noqa: E402

DEFAULT_DATASET = Path(__file__).parent / "datasets" / "drafts.golden.jsonl"
RESULTS_DIR = Path(__file__).parent / "results"


def load_cases(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def fixed_triage(case: dict) -> Classification:
    """Rebuild the case's stated verdict as a Classification.

    Urgency, budget signal and extracted details are not what drafting is being
    measured on, so they take neutral values rather than being labelled per case.
    """
    t = case["triage"]
    return Classification(
        intent=t["intent"],
        qualified=t["qualified"],
        reasoning=t["reasoning"],
        urgency="medium",
        budget_signal="none",
        details=ExtractedDetails(),
        needs_human=t["needs_human"],
        confidence=1.0,
        summary=t["reasoning"],
    )


def run_case(case: dict, provider, model: str | None) -> tuple[DraftCaseResult, dict]:
    enquiry = Enquiry(id=case["id"], subject=case.get("subject"), body=case["body"])
    record, report = draft_reply(
        enquiry,
        fixed_triage(case),
        SAMPLE_KNOWLEDGE,
        provider=provider,
        model=model,
    )
    result = score_draft(case["id"], case["expected"], record.draft, report, case.get("notes", ""))
    return result, {
        "body": record.draft.body,
        "open_questions": record.draft.open_questions,
        "claims": [
            {"statement": c.statement, "source_doc_id": c.source_doc_id}
            for c in record.draft.claims
        ],
        "usage": {
            "input_tokens": record.input_tokens,
            "output_tokens": record.output_tokens,
            "latency_ms": record.latency_ms,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Frontdesk drafting eval.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--provider", default=None, choices=available())
    parser.add_argument("--model", default=None)
    parser.add_argument("--label", default=None)
    parser.add_argument("--concurrency", type=int, default=None)
    args = parser.parse_args()

    provider = get_provider(args.provider)
    concurrency = args.concurrency or provider.safe_concurrency
    model = args.model or get_settings().frontdesk_model or provider.default_model

    cases = load_cases(args.dataset)
    print(
        f"Drafting {len(cases)} cases from {args.dataset.name} on "
        f"{provider.name}/{model} (concurrency {concurrency})\n"
    )

    results: list[DraftCaseResult] = []
    details: dict[str, dict] = {}
    errors: list[tuple[dict, Exception]] = []

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = {pool.submit(run_case, c, provider, model): c for c in cases}
        for future in as_completed(futures):
            case = futures[future]
            try:
                result, detail = future.result()
            except Exception as exc:  # noqa: BLE001 - a crashed case is a result too
                errors.append((case, exc))
                print(f"  ERROR {case['id']}: {exc}")
                continue
            results.append(result)
            details[result.case_id] = detail
            failed = [name for name, ok in result.checks.items() if not ok]
            mark = "pass" if result.passed else "FAIL"
            suffix = "" if result.passed else f"  missed: {', '.join(failed)}"
            print(f"  {mark}  {result.case_id}{suffix}")

    summary = summarize_drafts(results)
    print("\n--- Summary ---")
    for key, value in summary.items():
        print(f"{key:24} {value:.3f}" if isinstance(value, float) else f"{key:24} {value}")
    if errors:
        print(f"{'errored_cases':24} {len(errors)}")

    failed = [r for r in results if not r.passed]
    if failed:
        print("\n--- Failures ---")
        for r in sorted(failed, key=lambda r: r.case_id):
            missed = [name for name, ok in r.checks.items() if not ok]
            print(f"\n{r.case_id}  missed: {', '.join(missed)}")
            for key in (
                "missing_deferrals", "missing_mentions", "grounding", "action", "cited", "leaked",
            ):
                print(f"  {key}: {r.detail[key]}")
            if r.notes:
                print(f"  why it matters: {r.notes}")
            print(f"  drafted: {details[r.case_id]['body'][:300]}")

    RESULTS_DIR.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    label = args.label or f"drafts-{provider.name}-{model}"
    safe = "".join(c if c.isalnum() or c in "-_." else "-" for c in label)
    out = RESULTS_DIR / f"{stamp}-{safe}.json"
    out.write_text(
        json.dumps(
            {
                "label": label,
                "run_at": stamp,
                "dataset": args.dataset.name,
                "provider": provider.name,
                "model": model,
                "summary": summary,
                "cases": [
                    {
                        "id": r.case_id,
                        "checks": r.checks,
                        "detail": r.detail,
                        **details[r.case_id],
                    }
                    for r in results
                ],
                "errors": [{"id": c["id"], "error": str(e)} for c, e in errors],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nwrote {out.relative_to(ROOT)}")
    return 1 if failed or errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
