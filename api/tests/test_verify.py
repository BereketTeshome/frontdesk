"""The grounding checks are the measurement instrument for phase 2, so they
need to be right before any number produced with them means anything."""

import pytest

from app.agent.verify import figures_in, verify_draft
from app.sample_knowledge import SAMPLE_KNOWLEDGE
from app.schemas import Claim, KnowledgeDoc, ReplyAction, ReplyDraft

DOCS = [
    KnowledgeDoc(id="pricing", title="Pricing", text="Our minimum project value is GBP 15,000."),
    KnowledgeDoc(id="process", title="Process", text="Discovery runs for two weeks."),
]


def draft(body: str, claims=None, action=ReplyAction.send_after_review) -> ReplyDraft:
    return ReplyDraft(
        body=body,
        claims=claims if claims is not None else [Claim(statement="x", source_doc_id="pricing")],
        recommended_action=action,
        confidence=0.9,
    )


# --- figure extraction -------------------------------------------------


def test_commas_and_trailing_zeros_normalize_to_one_figure():
    assert figures_in("15,000") == figures_in("15000") == figures_in("15000.00")


def test_number_words_are_found_so_digits_in_a_reply_match_prose_in_a_doc():
    # The docs say "two weeks"; a reply saying "2 weeks" is correct, not invented.
    assert "2" in figures_in("Discovery runs for two weeks.")


def test_word_boundaries_are_respected():
    assert "1" not in figures_in("We work with anyone.")  # 'one' inside 'anyone'


# --- citations ---------------------------------------------------------


def test_citation_to_a_nonexistent_document_is_reported():
    d = draft("We charge from 15,000.", [Claim(statement="x", source_doc_id="invented-doc")])
    report = verify_draft(d, DOCS)
    assert report.invalid_citations == ["invented-doc"]
    assert not report.is_grounded


def test_valid_citations_pass():
    d = draft("Our minimum is 15,000.", [Claim(statement="x", source_doc_id="pricing")])
    assert verify_draft(d, DOCS).is_grounded


def test_asserting_without_citing_anything_is_flagged_separately():
    d = draft("Our minimum is 15,000.", [])
    report = verify_draft(d, DOCS)
    assert report.uncited_when_claiming is True


# --- invented figures --------------------------------------------------


def test_a_figure_absent_from_the_documents_is_caught():
    # The failure this phase exists to prevent: a confident, invented price.
    report = verify_draft(draft("We could do this for around 9,500."), DOCS)
    assert report.unsupported_figures == ["9500"]
    assert not report.is_grounded


def test_quoting_the_senders_own_figure_back_is_not_invention():
    report = verify_draft(
        draft("You mentioned a budget of 40,000, which works."),
        DOCS,
        enquiry_text="We have about 40,000 to spend.",
    )
    assert report.is_grounded


def test_percent_in_a_doc_matches_a_percent_sign_in_the_reply():
    docs = [KnowledgeDoc(id="pricing", title="P", text="40 per cent on signature.")]
    assert verify_draft(draft("40% on signature."), docs).is_grounded


def _real_claim():
    return [Claim(statement="x", source_doc_id="pricing-engagements")]


def test_real_knowledge_base_supports_its_own_figures():
    body = "Our minimum project value is 15,000 and discovery starts at 6,000 for 2 weeks."
    report = verify_draft(draft(body, _real_claim()), SAMPLE_KNOWLEDGE)
    assert report.is_grounded, report.describe()


def test_a_plausible_but_invented_figure_against_the_real_base_is_caught():
    report = verify_draft(draft("Discovery starts at 7,500.", _real_claim()), SAMPLE_KNOWLEDGE)
    assert "7500" in report.unsupported_figures


def test_every_sample_doc_id_is_citable():
    # Guards against a doc being renamed while prompts still reference the old id.
    from app.sample_knowledge import KNOWLEDGE_BY_ID

    assert set(KNOWLEDGE_BY_ID) == {d.id for d in SAMPLE_KNOWLEDGE}
    for doc in SAMPLE_KNOWLEDGE:
        d = draft("No figures here.", [Claim(statement="x", source_doc_id=doc.id)])
        assert verify_draft(d, SAMPLE_KNOWLEDGE).invalid_citations == []


def test_describe_names_both_failure_kinds():
    d = draft("We charge 9,500.", [Claim(statement="x", source_doc_id="nope")])
    text = verify_draft(d, DOCS).describe()
    assert "nope" in text and "9500" in text
