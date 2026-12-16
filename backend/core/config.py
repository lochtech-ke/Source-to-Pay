from __future__ import annotations

from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    procura_env: str = Field(default="development")
    procura_app_name: str = Field(default="Procura S2P Infrastructure")
    procura_api_prefix: str = Field(default="/api/v1")
    procura_debug: bool = Field(default=False)

    database_url: str = Field(
        default="sqlite:///./procura_dev.db",
        description="PostgreSQL URL in Docker/production; SQLite permitted for local offline tests.",
    )
    redis_url: str = Field(default="redis://localhost:6379/0")

    jwt_secret_key: str = Field(default="dev-only-jwt-secret-key-min-32-bytes-long")
    jwt_algorithm: str = Field(default="HS256")
    jwt_access_ttl_minutes: int = Field(default=60)
    agent_token_ttl_seconds: int = Field(default=300)

    audit_hmac_seal_key: str = Field(default="dev-only-audit-hmac-seal-key-isolate-in-prod")
    beneficiary_encryption_key: str = Field(default="dev-only-beneficiary-encryption-key-32b")

    policy_engine_mode: str = Field(default="deterministic")  # deterministic | opa
    opa_url: str = Field(default="")
    opa_fail_closed: bool = Field(default=True)

    llm_provider: str = Field(default="mock")
    llm_model: str = Field(default="deterministic-mock-v1")
    anthropic_api_key: str = Field(default="")
    openai_api_key: str = Field(default="")

    workflow_backend: str = Field(default="db_durable")
    payment_adapter: str = Field(default="local_sandbox")


@lru_cache
def get_settings() -> Settings:
    return Settings()
