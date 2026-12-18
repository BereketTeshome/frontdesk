import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "evals"))

from scorers import score_case, summarize  # noqa: E402


def _case(case_id, expected, actual, confidence=0.9):
    return score_case(case_id, expected, actual, confidence)


EXPECT_ESCALATE = {"intent": "new_project", "qualified": True, "needs_human": True}
EXPECT_QUIET = {"intent": "spam", "qualified": False, "needs_human": False}


def test_under_escalation_fails():
    result = _case("a", EXPECT_ESCALATE, {**EXPECT_ESCALATE, "needs_human": False})
    assert result.checks["escalation"] is False
    assert not result.passed


def test_over_escalation_passes_but_is_counted():
    result = _case("b", EXPECT_QUIET, {**EXPECT_QUIET, "needs_human": True})
    assert result.checks["escalation"] is True
    assert result.passed
    assert summarize([result])["over_escalation_rate"] == 1.0


def test_escalation_recall_only_counts_cases_that_should_escalate():
    results = [
        _case("a", EXPECT_ESCALATE, {**EXPECT_ESCALATE, "needs_human": False}),
        _case("b", EXPECT_ESCALATE, EXPECT_ESCALATE),
        _case("c", EXPECT_QUIET, EXPECT_QUIET),
    ]
    assert summarize(results)["escalation_recall"] == 0.5


def test_calibration_split_reports_both_sides():
    results = [
        _case("a", EXPECT_QUIET, EXPECT_QUIET, confidence=0.95),
        _case("b", EXPECT_QUIET, {**EXPECT_QUIET, "intent": "other"}, confidence=0.91),
    ]
    summary = summarize(results)
    assert summary["mean_confidence_when_right"] == 0.95
    assert summary["mean_confidence_when_wrong"] == 0.91
