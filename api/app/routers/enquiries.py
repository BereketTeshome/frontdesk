"""HTTP surface for phase 1: submit an enquiry, get a classification back."""

from fastapi import APIRouter, HTTPException

from pydantic import BaseModel

from app.agent.classify import classify
from app.agent.draft import draft_reply
from app.sample_business import SAMPLE_PROFILE
from app.sample_knowledge import SAMPLE_KNOWLEDGE
from app.schemas import (
    BusinessProfile,
    ClassificationRecord,
    DraftRecord,
    Enquiry,
    KnowledgeDoc,
)

router = APIRouter(prefix="/enquiries", tags=["enquiries"])


@router.post("/classify", response_model=ClassificationRecord)
def classify_enquiry(
    enquiry: Enquiry,
    profile: BusinessProfile | None = None,
) -> ClassificationRecord:
    """Classify a single enquiry.

    `profile` is optional while there is one demo tenant; it becomes required
    once businesses are stored rather than hardcoded.
    """
    try:
        return classify(enquiry, profile or SAMPLE_PROFILE)
    except RuntimeError as exc:
        # The agent could not produce a usable verdict. Surface it rather than
        # returning a confident-looking default — a wrong verdict is worse here.
        raise HTTPException(status_code=502, detail=str(exc)) from exc


class TriagedReply(BaseModel):
    """Triage and draft together, with the grounding audit attached.

    The report travels with the draft rather than gating it: a reviewer needs to
    see what the agent wrote *and* why it is suspect. Returning only verified
    drafts would hide exactly the failures worth seeing.
    """

    triage: ClassificationRecord
    draft: DraftRecord
    grounded: bool
    grounding_detail: str


@router.post("/triage-and-draft", response_model=TriagedReply)
def triage_and_draft(
    enquiry: Enquiry,
    profile: BusinessProfile | None = None,
    knowledge: list[KnowledgeDoc] | None = None,
) -> TriagedReply:
    """Classify an enquiry and draft a grounded reply to it."""
    try:
        triage = classify(enquiry, profile or SAMPLE_PROFILE)
        record, report = draft_reply(
            enquiry,
            triage.classification,
            knowledge or SAMPLE_KNOWLEDGE,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return TriagedReply(
        triage=triage,
        draft=record,
        grounded=report.is_grounded,
        grounding_detail=report.describe(),
    )


@router.get("/knowledge", response_model=list[KnowledgeDoc])
def demo_knowledge() -> list[KnowledgeDoc]:
    """The documents replies are grounded in, so a reviewer can check citations."""
    return SAMPLE_KNOWLEDGE
