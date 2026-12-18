"""Runtime configuration, loaded from the environment or a .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env"), env_prefix="", extra="ignore"
    )

    # Which vendor answers. Gemini is the default because its free tier needs
    # no card; nothing in the agent depends on that choice.
    frontdesk_provider: str = "gemini"

    # Empty means "whatever the provider's default is", so switching provider
    # does not require also knowing its model IDs.
    frontdesk_model: str = ""

    # Anthropic-only. Other providers ignore it.
    frontdesk_effort: str = "medium"

    gemini_api_key: str = ""
    anthropic_api_key: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
