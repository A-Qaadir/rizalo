"""Centralised settings, loaded from environment via pydantic-settings.

Secrets never have defaults — a missing DATABASE_URL must fail loud at
boot, not fall back to something innocuous.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Core
    environment: Literal["local", "ci", "staging", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Data plane
    database_url: str = Field(
        ...,
        description="Postgres DSN, e.g. postgresql+psycopg://user:pw@host:5432/db",
    )
    redis_url: str = Field(..., description="Redis DSN, e.g. redis://host:6379/0")

    # AI
    anthropic_api_key: str | None = None
    anthropic_default_model: str = "claude-opus-4-7"

    # Per-tenant daily AI cost ceiling, in USD. None = unlimited
    # (back-compat default; Phase 10b shipped without a budget layer).
    # When set and a tenant's rolling 24h cost meets or exceeds this,
    # further AI calls return 429 until the clock rolls forward.
    ai_daily_usd_budget: float | None = None

    # Autonomy ceiling (platform-wide; tenant policy narrows further)
    autonomy_ceiling: Literal["L0", "L1", "L2", "L3", "L4", "L5"] = "L3"

    # On-disk layout for cloned repositories (tenant-scoped underneath).
    repo_storage_dir: str = "./.rizalo-data/repositories"


@lru_cache
def get_settings() -> Settings:
    return Settings()
