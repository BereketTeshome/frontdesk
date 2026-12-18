"""HTTP surface for phase 1: submit an enquiry, get a classification back."""

from fastapi import APIRouter, HTTPException

from app.agent.classify import classify
from app.sample_business import SAMPLE_PROFILE
from app.schemas import BusinessProfile, ClassificationRecord, Enquiry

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
