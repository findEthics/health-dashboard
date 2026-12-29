from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration settings loaded from environment variables."""

    google_client_id: str
    google_client_secret: str
    google_redirect_uri: str
    supabase_url: str
    supabase_service_role_key: str
    app_encryption_key: str
    app_encryption_keys: str = ""
    sync_webhook_secret: str
    hf_api_token: str = ""
    session_secret_key: str
    assistant_provider: str = "huggingface"
    session_expire_days: int = 30
    app_name: str = "Health Dashboard"
    debug: bool = False
    secure_cookies: bool = True
    frontend_url: str = ""  # Set to http://localhost:5173 in dev
    alert_webhook_url: str = ""
    alert_webhook_timeout: int = 5
    job_queue_name: str = "default"

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()  # type: ignore[call-arg]
