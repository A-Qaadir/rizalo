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
    # DEPRECATED (Phase 10d): process-level ANTHROPIC_API_KEY is no
    # longer the call-time source. Each tenant supplies their own key
    # via the BYOK API; the platform NEVER shares one key across
    # tenants. Kept as a typed field only so pre-10d .env files don't
    # crash pydantic; its value is ignored by get_ai_adapter_for_tenant.
    anthropic_api_key: str | None = None
    anthropic_default_model: str = "claude-opus-4-7"

    # Fernet key for AES-encrypting tenant-supplied AI credentials at
    # rest. Generate with:
    #   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    # Unset → AI feature is DISABLED platform-wide (tenants get 503
    # "AI is not available on this deployment"). This is deliberate:
    # we refuse to store secrets in plaintext just because an operator
    # forgot to configure encryption.
    ai_credentials_encryption_key: str | None = None

    # Per-tenant daily spend DEFAULT, in USD. Applied on tenant
    # creation; each tenant can raise or lower their own up to the
    # hard max below. None here would mean unlimited-by-default,
    # which we explicitly do NOT want — a new tenant must not be one
    # bad prompt away from a surprise bill.
    ai_default_daily_usd_budget: float = 5.0

    # Hard ceiling. No tenant can set their daily budget higher than
    # this without an operator config change. Protects against a
    # mis-click or compromised session running up a bill. $200/day
    # felt too high in review (Phase 10d); $50/day is ~$1500/month
    # which is already meaningful and further raising is an operator
    # decision.
    ai_max_daily_usd_budget: float = 50.0

    # Autonomy ceiling (platform-wide; tenant policy narrows further)
    autonomy_ceiling: Literal["L0", "L1", "L2", "L3", "L4", "L5"] = "L3"

    # On-disk layout for cloned repositories (tenant-scoped underneath).
    repo_storage_dir: str = "./.rizalo-data/repositories"


@lru_cache
def get_settings() -> Settings:
    return Settings()
