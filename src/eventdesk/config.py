"""Backend configuration. Never serialize settings into logs or API responses."""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Precedence: process environment, then `.env.local`, then `.env` (both git-ignored).

    `.env` holds your real/cloud values. `.env.local` is optional and overrides it for local
    development (e.g. the local Supabase stack); delete it to fall back to `.env`.
    """

    model_config = SettingsConfigDict(env_file=(".env", ".env.local"), extra="ignore")

    # Model
    anthropic_api_key: SecretStr = SecretStr("")
    anthropic_model: str = "claude-sonnet-5-5"

    # Supabase. Local defaults come from `supabase status`; the secret key is backend-only.
    supabase_url: str = "http://127.0.0.1:54321"
    supabase_publishable_key: str = ""
    supabase_secret_key: SecretStr = SecretStr("")
    # Only needed for projects/local stacks that still sign user JWTs with HS256.
    supabase_jwt_secret: SecretStr = SecretStr("")

    # Organization served by this deployment (single-org for now). Matches supabase/seed.sql.
    eventdesk_org_slug: str = "nsbe-demo"
    # Base URL that QR codes point to; use the laptop's LAN IP for phone check-in demos.
    eventdesk_public_base_url: str = "http://localhost:5173"
    eventdesk_cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Integrations
    google_service_account_file: str = ""
    google_calendar_id: str = ""
    slack_bot_token: SecretStr = SecretStr("")
    slack_channel_id: str = ""
    slack_test_channel_id: str = ""
    # Hard allowlist (comma-separated channel IDs). The Slack client refuses any other channel,
    # and is not created at all when this is empty. For the demo: only #bot-test.
    slack_allowed_channel_ids: str = ""

    # Observability
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")
    langfuse_host: str = "https://us.cloud.langfuse.com"

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.eventdesk_cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


def load_settings(env_file: str = ".env") -> Settings:
    """Backward-compatible loader used by older code paths and tests."""
    return Settings(_env_file=env_file)
