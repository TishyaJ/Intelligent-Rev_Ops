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
    # A missing key is safe: draft generation falls back to a local template.
    groq_api_key: str = ""
    draft_model: str = "groq/llama-3.1-8b-instant"
    llm_provider: str = "groq"  # groq | ollama
    ollama_model: str = "ollama/llama3.2:3b"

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

    # ── Draft generation ───────────────────────────────────────────────────
    draft_max_tokens: int = 500
    # Agents may recommend actions, but outbound communication always requires HITL.
    autonomy_mode: str = "recommend"  # observe | recommend | execute_safe

    # Load the large NLI model only after it has been downloaded locally.
    enable_huggingface_nli: bool = False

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
