from contextlib import asynccontextmanager
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.routers import assistant
from app.main import create_app


@asynccontextmanager
async def no_worker_lifespan(_app):
    """Keep endpoint tests deterministic; the background worker is unrelated."""
    yield


@pytest.mark.parametrize(
    ("endpoint", "mode", "expected_text"),
    [
        ("/api/assistant/morning-brief", "morning_brief", "Last night you slept"),
        ("/api/assistant/nightly-brief", "nightly_brief", "Today you logged"),
    ],
)
def test_brief_endpoint_returns_assistant_response_with_rate_limit(
    monkeypatch, endpoint, mode, expected_text
):
    """Brief endpoints must remain usable when SlowAPI rate limiting is active."""
    app = create_app()
    app.router.lifespan_context = no_worker_lifespan
    app.dependency_overrides[assistant.get_current_user] = lambda: {"id": "brief-test-user"}
    app.dependency_overrides[assistant.get_db] = lambda: MagicMock()

    async def fake_context(_user_id, request_mode, _params, _db):
        return {"mode": request_mode, "windows": {}, "user_profile": {}, "user_memories": []}

    monkeypatch.setattr(assistant, "build_context", fake_context)
    monkeypatch.setattr(assistant, "_log_run", lambda *_args, **_kwargs: None)

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post(endpoint)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["model_name"] == "mock"
    assert body["context_summary"]["mode"] == mode
    assert expected_text in body["output"]
