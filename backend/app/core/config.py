"""Application settings, read from environment variables (never hardcoded secrets)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", REPO_ROOT / "backend" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "PropIntel UAE"
    app_env: Literal["development", "test", "production"] = "development"
    app_version: str = "0.1.0"

    # Database
    database_url: str = "postgresql+psycopg://propintel:propintel@localhost:5432/propintel"
    db_pool_size: int = 5
    db_echo: bool = False
    db_connect_timeout_s: int = 5

    # Paths
    data_dir: Path = REPO_ROOT / "data"
    model_dir: Path = REPO_ROOT / "models" / "artifacts"

    # HTTP
    # NoDecode: the value is a comma-separated list (see _split_origins), not JSON.
    allowed_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:3000"])
    trust_proxy_headers: bool = False
    max_upload_mb: int = 512

    # Sessions and auth
    session_cookie_name: str = "propintel_session"
    session_ttl_hours: int = 12
    cookie_secure: bool = False
    password_min_length: int = 12
    login_max_failures: int = 5
    login_lockout_minutes: int = 15
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: SecretStr | None = None

    # Rate limits (requests per minute, per client)
    rate_limit_default: int = 120
    rate_limit_auth: int = 10
    rate_limit_ai: int = 12
    rate_limit_reports: int = 6

    # LLM provider abstraction. "offline" runs the agents with deterministic
    # templated narration over real tool outputs, so the app works without a key.
    llm_provider: Literal["openai", "offline"] = "offline"
    openai_api_key: SecretStr | None = None
    openai_base_url: str | None = None
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 45.0
    llm_max_retries: int = 2
    # USD per 1M tokens for cost monitoring; override per deployment.
    llm_price_input_per_m: float = 0.15
    llm_price_output_per_m: float = 0.60
    agent_timeout_seconds: float = 60.0
    agent_max_steps: int = 24

    # Analytics guardrails
    min_sample_size: int = 30
    min_comparables: int = 10

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, v: object) -> object:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def sample_dir(self) -> Path:
        return self.data_dir / "sample"

    @property
    def openai_enabled(self) -> bool:
        return self.llm_provider == "openai" and self.openai_api_key is not None


@lru_cache
def get_settings() -> Settings:
    return Settings()
