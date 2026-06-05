import os
import pytest
from cryptography.fernet import Fernet

# Generate a real Fernet key for tests
TEST_FERNET_KEY = Fernet.generate_key().decode()

@pytest.fixture(autouse=True)
def set_test_env(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "http://localhost:8000/api/auth/google/callback")
    monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
    monkeypatch.setenv("APP_ENCRYPTION_KEY", TEST_FERNET_KEY)
    monkeypatch.setenv("SYNC_WEBHOOK_SECRET", "test-sync-secret")
    monkeypatch.setenv("HF_API_TOKEN", "test-hf-token")
    monkeypatch.setenv("SESSION_SECRET_KEY", "test-session-secret-key-32-chars!!")
    monkeypatch.setenv("ASSISTANT_PROVIDER", "mock")
    # Clear LRU cache so settings are re-read with test env
    from app.config import get_settings
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
