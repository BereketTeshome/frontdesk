"""Deterministic grounding checks for a drafted reply.

The usual way to measure hallucination is to ask a second model whether the
first one made things up, which replaces a question you cannot answer with an
opinion you cannot check. Two properties here are decidable in plain code:

1. Every citation names a document that exists.
2. Every figure in the reply appears in the documents or in the enquiry itself.

Neither proves the reply is true. Together they catch the failure that actually
costs money — a confident, specific, invented number sent to a prospect.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.schemas import KnowledgeDoc, ReplyDraft

# Written-out numbers appear throughout the knowledge base ("two weeks", "three
# stages"). Without these, a reply that correctly says "2 weeks" would be
# reported as invented.
NUMBER_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "eleven": "11", "twelve": "12", "fourteen": "14", "fifteen": "15",
    "twenty": "20", "thirty": "30", "forty": "40", "fifty": "50", "sixty": "60",
    "seventy": "70", "eighty": "80", "ninety": "90", "hundred": "100",
}

_NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")

# Ordinals, dates and list markers are not factual claims about the business.
_IGNORABLE = {"1", "2", "3", "4", "5"}


def _normalize(token: str) -> str:
    """'15,000' and '15000' and '15000.00' are the same figure."""
    cleaned = token.replace(",", "")
    if "." in cleaned:
        cleaned = cleaned.rstrip("0").rstrip(".")
    return cleaned or "0"


def figures_in(text: str) -> set[str]:
    """Every numeric figure in `text`, digits and number-words alike."""
    found = {_normalize(m.group()) for m in _NUMBER_RE.finditer(text)}
    lowered = text.lower()
    for word, digits in NUMBER_WORDS.items():
        if re.search(rf"\b{word}\b", lowered):
            found.add(digits)
    return found


@dataclass
class GroundingReport:
    invalid_citations: list[str] = field(default_factory=list)
    uncited_when_claiming: bool = False
    unsupported_figures: list[str] = field(default_factory=list)

    @property
    def is_grounded(self) -> bool:
        return not self.invalid_citations and not self.unsupported_figures

    def describe(self) -> str:
        if self.is_grounded:
            return "grounded"
        parts = []
        if self.invalid_citations:
            parts.append(f"citations to nonexistent docs: {self.invalid_citations}")
        if self.unsupported_figures:
            parts.append(f"figures not in the documents: {self.unsupported_figures}")
        return "; ".join(parts)


def verify_draft(
    draft: ReplyDraft,
    knowledge: list[KnowledgeDoc],
    enquiry_text: str = "",
) -> GroundingReport:
    """Check a draft against the documents it was supposed to be grounded in.

    `enquiry_text` is allowed as a source because quoting the sender's own
    figures back to them is correct behaviour, not invention.
    """
    known_ids = {doc.id for doc in knowledge}
    report = GroundingReport()

    report.invalid_citations = sorted(
        {c.source_doc_id for c in draft.claims if c.source_doc_id not in known_ids}
    )

    supported = set()
    for doc in knowledge:
        supported |= figures_in(doc.text)
    supported |= figures_in(enquiry_text)
    supported |= _IGNORABLE

    report.unsupported_figures = sorted(figures_in(draft.body) - supported)

    # A reply that asserts facts without citing anything is unverifiable even
    # when every figure happens to check out.
    report.uncited_when_claiming = bool(draft.body.strip()) and not draft.claims

    return report
