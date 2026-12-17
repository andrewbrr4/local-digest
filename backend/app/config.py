"""Settings, read from the environment (and `.env` at the repo root in local dev)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", REPO_ROOT / "backend" / ".env"),
        extra="ignore",
    )

    environment: Literal["dev", "prod", "test"] = "dev"

    # Public origin of the site, for absolute links in emails and redirects (never taken from the
    # request Host header, which a client controls). The API is served under it at /api: the
    # Vite dev server proxies it locally, nginx proxies it in production.
    app_url: str = "http://localhost:5173"

    # --- Database ---
    # Local dev: unset, which means the docker compose `db` service (see sqlalchemy_url).
    # Cloud Run: leave unset and set DB_SOCKET_PATH + DB_PASSWORD instead.
    database_url: str | None = None
    db_socket_path: str | None = None
    db_user: str = "postgres"
    db_password: SecretStr | None = None
    db_name: str = "local_digest"

    # --- Anthropic ---
    anthropic_api_key: SecretStr | None = None
    # Research + writing. Search quality is the product, so this defaults to the strongest model.
    research_model: str = "claude-opus-5-5"
    research_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    # Shortlisting is high-volume per-item scoring; the spec calls for a lightweight model here.
    shortlist_model: str = "claude-haiku-5-5"
    web_search_max_uses: int = 8

    # --- Langfuse (tracing is a no-op when keys are unset) ---
    langfuse_public_key: str | None = None
    langfuse_secret_key: SecretStr | None = None
    langfuse_base_url: str | None = None

    # --- Email ---
    # With no RESEND_API_KEY, emails are written to backend/.outbox/ and logged instead of sent.
    resend_api_key: SecretStr | None = None
    email_from: str = "Local Digest <digest@localdigest.app>"

    # --- Auth ---
    session_secret: SecretStr = SecretStr("dev-insecure-change-me")
    session_max_age_days: int = 30
    magic_link_max_age_minutes: int = 30

    # --- Scheduled runs (Cloud Scheduler sends this in X-Cron-Secret) ---
    cron_secret: SecretStr | None = None

    # --- Pipeline tuning ---
    digest_window_days: int = 7
    digest_max_items: int = 8
    shortlist_min_score: float = 5.0
    pipeline_concurrency: int = 4

    @property
    def sqlalchemy_url(self) -> str:
        if self.database_url:
            return self.database_url
        if self.db_socket_path:
            pw = self.db_password.get_secret_value() if self.db_password else ""
            return (
                f"postgresql+asyncpg://{self.db_user}:{pw}@/{self.db_name}"
                f"?host={self.db_socket_path}"
            )
        return "postgresql+asyncpg://postgres:postgres@localhost:5433/local_digest"

    @property
    def is_prod(self) -> bool:
        return self.environment == "prod"


@lru_cache
def get_settings() -> Settings:
    return Settings()
