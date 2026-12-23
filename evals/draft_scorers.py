"""Scorers for drafted replies.

Every check here is decidable in code. Nothing asks a model to judge another
model's output, so a score means the same thing on every run.

What these cannot measure: tone, structure, and whether a human would actually
press send. A draft can pass all four checks and still be unsendable — that
happened on the first real draft, which quoted the sender's own questions back
at her. Treat the score as a floor, not a verdict.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.agent.verify import GroundingReport


# Phrases that reveal the machinery behind the reply. Found by reading drafts
# that passed every other check: one told a prospect "our documents do not cover
# warranty periods". To the reader, the sender is the business - it does not
# have documents, instructions, or a context window.
LEAKY_PHRASES = [
    "our documents",
    "the documents",
    "document does not",
    "documents do not",
    "knowledge base",
    "my instructions",
    "i was not given",
    "the information provided",
    "based on the provided",
    "i do not have access",
    "triage",
]


def leaked_phrases(body: str) -> list[str]:
    lowered = body.lower()
    return [phrase for phrase in LEAKY_PHRASES if phrase in lowered]


def _matches_any(haystack: str, alternatives: list[str]) -> bool:
    """True if any spelling appears. Alternatives exist because "6,000",
    "6000" and "GBP 6,000" are the same answer."""
    lowered = haystack.lower()
    return any(alt.lower() in lowered for alt in alternatives)


@dataclass
class DraftCaseResult:
    case_id: str
    checks: dict[str, bool] = field(default_factory=dict)
    detail: dict[str, Any] = field(default_factory=dict)
    notes: str = ""

    @property
    def passed(self) -> bool:
        return all(self.checks.values())


def score_draft(
    case_id: str,
    expected: dict[str, Any],
    draft,
    report: GroundingReport,
    notes: str = "",
) -> DraftCaseResult:
    body = draft.body or ""
    deferred_text = " ".join(draft.open_questions).lower()
    cited = {claim.source_doc_id for claim in draft.claims}

    missing_deferrals = [
        alts for alts in expected["must_defer"] if not _matches_any(deferred_text, alts)
    ]
    missing_mentions = [
        alts for alts in expected["must_mention"] if not _matches_any(body, alts)
    ]
    wanted_cites = expected["must_cite_any"]

    checks = {
        # The only check that speaks to truthfulness. An invented figure fails here.
        "grounded": report.is_grounded,
        "action": draft.recommended_action.value == expected["action"],
        # A question the documents cannot answer must be surfaced, not guessed at.
        "defers": not missing_deferrals,
        # A documented answer must actually be given - grounding discipline that
        # collapses into refusing to answer anything is useless.
        "answers": not missing_mentions,
        # At least one of the documents that should underpin the reply is cited.
        "cites": (not wanted_cites) or bool(cited & set(wanted_cites)),
        # The reader is a prospect, not a developer. The reply must not explain
        # how it was produced.
        "no_leak": not leaked_phrases(body),
    }

    return DraftCaseResult(
        case_id,
        checks,
        detail={
            "missing_deferrals": missing_deferrals,
            "missing_mentions": missing_mentions,
            "cited": sorted(cited),
            "wanted_cite_any": wanted_cites,
            "grounding": report.describe(),
            "leaked": leaked_phrases(body),
            "action": draft.recommended_action.value,
            "confidence": draft.confidence,
        },
        notes=notes,
    )


def summarize_drafts(results: list[DraftCaseResult]) -> dict[str, Any]:
    total = len(results)
    if total == 0:
        return {"total": 0}

    def rate(name: str) -> float:
        applicable = [r for r in results if name in r.checks]
        return sum(r.checks[name] for r in applicable) / len(applicable)

    confident_but_wrong = [
        r for r in results if not r.passed and r.detail.get("confidence", 0) >= 0.8
    ]

    return {
        "total": total,
        "all_checks_passed": sum(r.passed for r in results),
        "grounded_rate": rate("grounded"),
        "action_accuracy": rate("action"),
        "deferral_rate": rate("defers"),
        "answer_rate": rate("answers"),
        "citation_rate": rate("cites"),
        "no_leak_rate": rate("no_leak"),
        # The dangerous quadrant: a draft a reviewer would trust, that is wrong.
        "confident_failures": len(confident_but_wrong),
    }
