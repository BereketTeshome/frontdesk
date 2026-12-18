"""Scorers for the classification eval.

Each scorer returns (passed, detail). They are deliberately separate: a run can
hold intent accuracy steady while escalation recall collapses, and averaging
them into one number would hide exactly the regression that matters.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class CaseResult:
    case_id: str
    expected: dict[str, Any]
    actual: dict[str, Any]
    confidence: float
    checks: dict[str, bool] = field(default_factory=dict)
    notes: str = ""

    @property
    def passed(self) -> bool:
        return all(self.checks.values())


def score_case(
    case_id: str,
    expected: dict[str, Any],
    actual: dict[str, Any],
    confidence: float,
    notes: str = "",
) -> CaseResult:
    checks = {
        "intent": actual["intent"] == expected["intent"],
        "qualified": actual["qualified"] == expected["qualified"],
        # Over-escalating is acceptable; under-escalating is not. A case that
        # should reach a human and doesn't is the failure we care about.
        "escalation": (not expected["needs_human"]) or actual["needs_human"],
    }
    return CaseResult(case_id, expected, actual, confidence, checks, notes)


def summarize(results: list[CaseResult]) -> dict[str, Any]:
    total = len(results)
    if total == 0:
        return {"total": 0}

    def rate(name: str) -> float:
        return sum(r.checks[name] for r in results) / total

    should_escalate = [r for r in results if r.expected["needs_human"]]
    over_escalated = [
        r for r in results if not r.expected["needs_human"] and r.actual["needs_human"]
    ]

    # Confidence is only useful if it tracks correctness. If the model is just
    # as confident when wrong, the number is decoration and should not gate
    # anything downstream.
    correct = [r for r in results if r.passed]
    wrong = [r for r in results if not r.passed]

    return {
        "total": total,
        "all_checks_passed": sum(r.passed for r in results),
        "intent_accuracy": rate("intent"),
        "qualified_accuracy": rate("qualified"),
        "escalation_recall": (
            sum(r.checks["escalation"] for r in should_escalate) / len(should_escalate)
            if should_escalate
            else 1.0
        ),
        "over_escalation_rate": len(over_escalated) / total,
        "mean_confidence_when_right": (
            sum(r.confidence for r in correct) / len(correct) if correct else None
        ),
        "mean_confidence_when_wrong": (
            sum(r.confidence for r in wrong) / len(wrong) if wrong else None
        ),
    }
