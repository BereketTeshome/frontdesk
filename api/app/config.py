"""Runtime configuration, loaded from the environment or a .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env"), env_prefix="", extra="ignore"
    )

    anthropic_api_key: str = ""

    # Kept in the environment rather than hardcoded so the eval runner can
    # sweep models and effort levels without touching application code.
    frontdesk_model: str = "claude-opus-5"
    frontdesk_effort: str = "medium"


@lru_cache
def get_settings() -> Settings:
    return Settings()
