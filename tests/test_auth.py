import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app, raise_server_exceptions=False)

def test_auth_start_redirects():
    """GET /api/auth/google/start should redirect to Google."""
    resp = client.get("/api/auth/google/start", allow_redirects=False)
    assert resp.status_code == 307
    assert "accounts.google.com" in resp.headers["location"]

def test_auth_status_unauthenticated():
    """GET /api/auth/status without cookie should return 401."""
    resp = client.get("/api/auth/status")
    assert resp.status_code == 401

def test_callback_missing_code():
    """Callback without code should redirect to /connect with error."""
    resp = client.get("/api/auth/google/callback", allow_redirects=False)
    assert resp.status_code in (302, 307)
    assert "error" in resp.headers["location"]

def test_disconnect_unauthenticated():
    """POST /api/auth/disconnect without session should return 401."""
    resp = client.post("/api/auth/disconnect")
    assert resp.status_code == 401
