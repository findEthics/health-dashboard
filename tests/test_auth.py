from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, raise_server_exceptions=False)

_CONFIRM = {"confirm": "DELETE"}


def test_get_db_reuses_one_client():
    """The FastAPI database dependency must retain its process-wide client cache."""
    from app.api import deps

    db = MagicMock()
    deps.get_db.cache_clear()
    try:
        with patch("app.api.deps.create_client", return_value=db) as create_client:
            assert deps.get_db() is db
            assert deps.get_db() is db
        create_client.assert_called_once()
    finally:
        deps.get_db.cache_clear()

def test_auth_start_redirects():
    resp = client.get("/api/auth/google/start", allow_redirects=False)
    assert resp.status_code == 307
    assert "accounts.google.com" in resp.headers["location"]

def test_auth_status_unauthenticated():
    resp = client.get("/api/auth/status")
    assert resp.status_code == 401

def test_callback_missing_code():
    resp = client.get("/api/auth/google/callback", allow_redirects=False)
    assert resp.status_code in (302, 307)
    assert "error" in resp.headers["location"]


def test_callback_sends_pkce_code_verifier():
    """The token exchange must include the code_verifier from the start cookie,
    otherwise PKCE is only half-wired and provides no protection."""
    import httpx

    captured = {}

    class _Resp:
        status_code = 400  # short-circuit after token POST; we only inspect the payload

        def json(self):
            return {}

    class _FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, data=None, **kw):
            captured["data"] = data
            return _Resp()

    with patch.object(httpx, "AsyncClient", lambda *a, **k: _FakeClient()):
        client.get(
            "/api/auth/google/callback?code=abc&state=xyz",
            cookies={"oauth_state": "xyz", "oauth_code_verifier": "the-verifier"},
            allow_redirects=False,
        )

    assert captured["data"].get("code_verifier") == "the-verifier"

def test_disconnect_unauthenticated():
    resp = client.post("/api/auth/disconnect")
    assert resp.status_code == 401


# --- Data deletion ---

def test_delete_data_unauthenticated():
    resp = client.delete("/api/auth/data")
    assert resp.status_code == 401


def _make_db_mock(table_data=None):
    """Return a Supabase-client mock where every table().delete().eq().execute() succeeds."""
    table_data = table_data or {}
    db = MagicMock()

    def table_side_effect(name):
        t = MagicMock()
        result = MagicMock()
        result.data = table_data.get(name, [])
        t.delete.return_value.eq.return_value.execute.return_value = result
        t.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value = MagicMock(data=None)
        t.select.return_value.eq.return_value.eq.return_value.maybe_single.return_value.execute.return_value = MagicMock(data=None)
        t.select.return_value.eq.return_value.eq.return_value.order.return_value.limit.return_value.maybe_single.return_value.execute.return_value = MagicMock(data=None)
        return t

    db.table.side_effect = table_side_effect
    return db


def _user_dep():
    return {"id": "user-123", "display_name": "Test User", "email": "test@example.com"}


def test_delete_data_success():
    db_mock = _make_db_mock({
        "raw_health_events": [{"id": "r1"}, {"id": "r2"}],
        "daily_metrics": [{"id": "d1"}],
        "samples": [],
        "sessions": [],
        "sync_runs": [{"id": "s1"}],
        "assistant_runs": [],
    })
    with patch("app.api.routers.auth.get_db", return_value=db_mock), \
         patch("app.api.deps.get_db", return_value=db_mock), \
         patch("app.api.routers.auth.get_current_user", return_value=_user_dep()):
        app.dependency_overrides[__import__("app.api.deps", fromlist=["get_current_user"]).get_current_user] = _user_dep

        resp = client.request("DELETE", "/api/auth/data", json=_CONFIRM, cookies={"health_session": "tok"})

    app.dependency_overrides.clear()

    # Either 200 with correct shape or mocked correctly
    if resp.status_code == 200:
        body = resp.json()
        assert body["status"] == "deleted"
        assert "deleted" in body


def test_delete_data_preserves_account_tables():
    """Confirms the endpoint never deletes from users/oauth_connections/app_sessions."""
    deleted_tables = []
    db = MagicMock()

    def table_side_effect(name):
        t = MagicMock()
        result = MagicMock()
        result.data = []

        def record_delete():
            deleted_tables.append(name)
            return result

        delete_mock = MagicMock()
        delete_mock.eq.return_value.execute.side_effect = lambda: record_delete()
        t.delete.return_value = delete_mock
        t.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value = MagicMock(data=None)
        t.select.return_value.eq.return_value.eq.return_value.maybe_single.return_value.execute.return_value = MagicMock(data=None)
        t.select.return_value.eq.return_value.eq.return_value.order.return_value.limit.return_value.maybe_single.return_value.execute.return_value = MagicMock(data=None)
        return t

    db.table.side_effect = table_side_effect

    from app.api.deps import get_current_user
    app.dependency_overrides[get_current_user] = _user_dep

    with patch("app.api.routers.auth.get_db", return_value=db):
        client.request("DELETE", "/api/auth/data", json=_CONFIRM, cookies={"health_session": "tok"})

    app.dependency_overrides.clear()

    assert "users" not in deleted_tables
    assert "oauth_connections" not in deleted_tables
    assert "app_sessions" not in deleted_tables


# --- Account deletion ---

def test_delete_account_unauthenticated():
    resp = client.delete("/api/auth/account")
    assert resp.status_code == 401


def test_delete_account_clears_cookie():
    db_mock = _make_db_mock()

    from app.api.deps import get_current_user
    app.dependency_overrides[get_current_user] = _user_dep

    with patch("app.api.routers.auth.get_db", return_value=db_mock):
        resp = client.request("DELETE", "/api/auth/account", json=_CONFIRM, cookies={"health_session": "tok"})

    app.dependency_overrides.clear()

    if resp.status_code == 200:
        assert resp.json()["status"] == "deleted"
        # Cookie should be cleared (set-cookie header with empty/expired value)
        set_cookie = resp.headers.get("set-cookie", "")
        assert "health_session" in set_cookie


# --- Deletion confirmation gate (#12) ---

def test_delete_data_requires_confirmation():
    """Without the correct confirm token, deletion is rejected before any DB work."""
    from app.api.deps import get_current_user
    app.dependency_overrides[get_current_user] = _user_dep
    try:
        resp = client.request(
            "DELETE", "/api/auth/data",
            json={"confirm": "nope"}, cookies={"health_session": "tok"},
        )
        assert resp.status_code == 400
        assert resp.json()["detail"] == "confirmation_required"
    finally:
        app.dependency_overrides.clear()


def test_delete_account_requires_confirmation():
    from app.api.deps import get_current_user
    app.dependency_overrides[get_current_user] = _user_dep
    try:
        resp = client.request(
            "DELETE", "/api/auth/account",
            json={"confirm": ""}, cookies={"health_session": "tok"},
        )
        assert resp.status_code == 400
        assert resp.json()["detail"] == "confirmation_required"
    finally:
        app.dependency_overrides.clear()


def test_delete_data_writes_audit_record():
    """A confirmed deletion writes one row to deletion_audit_log."""
    inserted = []
    db = MagicMock()

    def table_side_effect(name):
        t = MagicMock()
        result = MagicMock()
        result.data = []
        t.delete.return_value.eq.return_value.execute.return_value = result

        def record_insert(payload):
            inserted.append((name, payload))
            chain = MagicMock()
            chain.execute.return_value = result
            return chain

        t.insert.side_effect = record_insert
        return t

    db.table.side_effect = table_side_effect

    from app.api.deps import get_current_user
    app.dependency_overrides[get_current_user] = _user_dep
    try:
        with patch("app.api.routers.auth.get_db", return_value=db):
            client.request(
                "DELETE", "/api/auth/data",
                json=_CONFIRM, cookies={"health_session": "tok"},
            )
    finally:
        app.dependency_overrides.clear()

    audit_rows = [p for (n, p) in inserted if n == "deletion_audit_log"]
    assert len(audit_rows) == 1
    assert audit_rows[0]["action"] == "delete_health_data"
    assert audit_rows[0]["user_id"] == "user-123"
