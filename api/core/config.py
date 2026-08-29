"""
Central configuration — every setting lives here.
Loaded once at startup from environment variables (or .env file).
Import `settings` anywhere; never use os.getenv() directly in business logic.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # ── App ────────────────────────────────────────────────────────────────
    app_name: str = "RevOps AI"
    app_version: str = "0.1.0"
    debug: bool = False

    # ── CORS ───────────────────────────────────────────────────────────────
    # Comma-separated list of allowed origins, e.g. "http://localhost:5173,https://myapp.com"
    # Never use "*" with credentials. Frontend origin must be explicit.
    allowed_origins: str = "http://localhost:5173"

    # ── Database ───────────────────────────────────────────────────────────
    # Format: postgresql+asyncpg://user:password@host:port/dbname
    database_url: str = "postgresql+asyncpg://revops:revops@localhost:5432/revops"

    # ── LLM Providers ─────────────────────────────────────────────────────
    # At least GROQ_API_KEY is required. Others are optional fallbacks.
    groq_api_key: str = ""
    openai_api_key: str = ""           # Optional: fallback if Groq rate-limits
    anthropic_api_key: str = ""        # Optional: secondary fallback

    # Which model to use for draft generation (overridable per-environment)
    draft_model: str = "groq/llama-3.1-8b-instant"
    draft_model_fallback: str = "gpt-4o-mini"

    # ── HubSpot ───────────────────────────────────────────────────────────
    hubspot_client_secret: str = ""    # Used to verify webhook HMAC signatures
    hubspot_access_token: str = ""     # Used to call HubSpot API (read accounts)
    hubspot_api_base_url: str = "https://api.hubapi.com"
    hubspot_sync_limit: int = 100

    # Safe default: no email leaves the application until changed deliberately.
    email_delivery_mode: str = "disabled"  # disabled | test | live
    resend_api_key: str = ""
    email_from: str = ""
    email_test_recipients: str = ""

    @property
    def email_test_recipients_list(self) -> list[str]:
        return [email.strip().lower() for email in self.email_test_recipients.split(",") if email.strip()]

    # ── Agents ────────────────────────────────────────────────────────────
    # Max tokens for generated email draft
    draft_max_tokens: int = 500
    # Max number of revision loops before giving up
    max_revision_loops: int = 3

    # ── Data paths ────────────────────────────────────────────────────────
    telemetry_csv_path: str = "data/mock_datasets/telemetry.csv"
    test_fixture_csv_path: str = "data/mock_datasets/fixture_small.csv"

    @property
    def allowed_origins_list(self) -> list[str]:
        """Parse comma-separated ALLOWED_ORIGINS into a Python list."""
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Return the singleton Settings instance.
    Cached after first call — reads .env exactly once at startup.

    Usage:
        from api.core.config import get_settings
        settings = get_settings()
        print(settings.app_version)
    """
    return Settings()


# Module-level alias for convenience
settings = get_settings()
