"""Frontdesk API."""

from fastapi import FastAPI

from app.routers import enquiries
from app.sample_business import SAMPLE_PROFILE

app = FastAPI(
    title="Frontdesk",
    description="Inbound enquiry agent for small service businesses.",
    version="0.1.0",
)

app.include_router(enquiries.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/demo/profile")
def demo_profile() -> dict:
    """The business the demo classifies against, so the UI can show the rules."""
    return SAMPLE_PROFILE.model_dump()
