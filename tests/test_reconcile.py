"""Tests for nightly reconcile sweep — SyncService.run_reconcile_all_users and /api/sync/reconcile endpoint."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.services.sync_service import SyncService

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_db(users, connections):
    """Build a mock Supabase db that returns given users and per-user connections."""
    db = MagicMock()

    def table_factory(name):
        t = MagicMock()

        if name == "users":
            t.select.return_value.eq.return_value.execute.return_value = MagicMock(data=users)

        elif name == "oauth_connections":
            def _select(*a, **kw):
                s = MagicMock()
                def _eq1(col, val):
                    e = MagicMock()
                    def _eq2(col2, val2):
                        e2 = MagicMock()
                        def _eq3(col3, val3):
                            e3 = MagicMock()
                            # Return connection data keyed by user_id
                            conn_data = connections.get(val)
                            e3.maybe_single.return_value.execute.return_value = MagicMock(data=conn_data)
                            return e3
                        e2.eq = _eq3
                        return e2
                    e.eq = _eq2
                    return e
                s.eq = _eq1
                return s
            t.select = _select
            # Support update() calls
            t.update.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock()

        elif name == "sync_runs":
            insert_mock = MagicMock()
            insert_mock.execute.return_value = MagicMock(data=[{"id": "run-1"}])
            t.insert.return_value = insert_mock
            t.update.return_value.eq.return_value.execute.return_value = MagicMock()

        else:
            # raw_health_events, daily_metrics, sessions, samples
            t.upsert.return_value.execute.return_value = MagicMock(data=[])
            t.select.return_value.eq.return_value.order.return_value.execute.return_value = MagicMock(data=[])
            t.update.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock()

        return t

    db.table.side_effect = table_factory
    return db


# ---------------------------------------------------------------------------
# run_reconcile_all_users
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_reconcile_no_users():
    db = _make_db(users=[], connections={})
    with patch("app.services.sync_service.get_db", return_value=db):
        result = await SyncService.run_reconcile_all_users()
    assert result["total"] == 0
    assert result["completed"] == 0
    assert result["skipped"] == 0
    assert result["failed"] == 0


@pytest.mark.asyncio
async def test_reconcile_skips_user_without_connection():
    db = _make_db(
        users=[{"id": "user-1"}],
        connections={"user-1": None},  # no active connection
    )
    with patch("app.services.sync_service.get_db", return_value=db):
        result = await SyncService.run_reconcile_all_users()
    assert result["total"] == 1
    assert result["skipped"] == 1
    assert result["completed"] == 0
    assert result["details"][0]["status"] == "skipped"
    assert result["details"][0]["reason"] == "no_active_connection"


@pytest.mark.asyncio
async def test_reconcile_completes_for_active_user():
    db = _make_db(
        users=[{"id": "user-1"}],
        connections={"user-1": {"refresh_token_encrypted": "enc-token"}},
    )
    with (
        patch("app.services.sync_service.get_db", return_value=db),
        patch("app.services.sync_service.GoogleHealthClient.refresh_access_token", new_callable=AsyncMock, return_value="new-token"),
        patch("app.services.sync_service.SyncService._fetch_and_store_steps", new_callable=AsyncMock, return_value=5),
        patch("app.services.sync_service.SyncService._fetch_and_store_heart_rate_daily", new_callable=AsyncMock, return_value=3),
        patch("app.services.sync_service.SyncService._fetch_and_store_heart_rate_intraday", new_callable=AsyncMock, return_value=10),
        patch("app.services.sync_service.SyncService._fetch_and_store_sleep_sessions", new_callable=AsyncMock, return_value=2),
        patch("app.services.sync_service.SyncService._fetch_and_store_workout_sessions", new_callable=AsyncMock, return_value=1),
        patch("app.services.sync_service.SyncService._fetch_and_store_weight", new_callable=AsyncMock, return_value=4),
        patch("app.services.sync_service.SyncService._fetch_and_store_body_fat", new_callable=AsyncMock, return_value=0),
        patch("app.services.sync_service.SyncService._compute_rolling_averages", new_callable=AsyncMock),
        patch("app.services.sync_service.encrypt", return_value="enc-new-token"),
    ):
        result = await SyncService.run_reconcile_all_users()

    assert result["total"] == 1
    assert result["completed"] == 1
    assert result["failed"] == 0
    assert result["details"][0]["status"] == "completed"
    assert result["details"][0]["records_processed"] == 15  # 5+3+2+1+4 (reconcile excludes intraday HR)


@pytest.mark.asyncio
async def test_reconcile_records_failure_and_continues():
    db = _make_db(
        users=[{"id": "user-1"}, {"id": "user-2"}],
        connections={
            "user-1": {"refresh_token_encrypted": "enc-1"},
            "user-2": {"refresh_token_encrypted": "enc-2"},
        },
    )

    call_count = 0

    async def flaky_refresh(encrypted):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise RuntimeError("token refresh failed")
        return "new-token"

    with (
        patch("app.services.sync_service.get_db", return_value=db),
        patch("app.services.sync_service.GoogleHealthClient.refresh_access_token", side_effect=flaky_refresh),
        patch("app.services.sync_service.SyncService._fetch_and_store_steps", new_callable=AsyncMock, return_value=2),
        patch("app.services.sync_service.SyncService._fetch_and_store_heart_rate_daily", new_callable=AsyncMock, return_value=0),
        patch("app.services.sync_service.SyncService._fetch_and_store_heart_rate_intraday", new_callable=AsyncMock, return_value=0),
        patch("app.services.sync_service.SyncService._fetch_and_store_sleep_sessions", new_callable=AsyncMock, return_value=0),
        patch("app.services.sync_service.SyncService._fetch_and_store_workout_sessions", new_callable=AsyncMock, return_value=0),
        patch("app.services.sync_service.SyncService._fetch_and_store_weight", new_callable=AsyncMock, return_value=0),
        patch("app.services.sync_service.SyncService._fetch_and_store_body_fat", new_callable=AsyncMock, return_value=0),
        patch("app.services.sync_service.SyncService._compute_rolling_averages", new_callable=AsyncMock),
        patch("app.services.sync_service.encrypt", return_value="enc-new"),
    ):
        result = await SyncService.run_reconcile_all_users()

    assert result["total"] == 2
    assert result["failed"] == 1
    assert result["completed"] == 1
    statuses = {d["user_id"]: d["status"] for d in result["details"]}
    assert statuses["user-1"] == "failed"
    assert statuses["user-2"] == "completed"


@pytest.mark.asyncio
async def test_reconcile_multiple_users_all_succeed():
    users = [{"id": f"user-{i}"} for i in range(3)]
    connections = {f"user-{i}": {"refresh_token_encrypted": f"enc-{i}"} for i in range(3)}
    db = _make_db(users=users, connections=connections)

    with (
        patch("app.services.sync_service.get_db", return_value=db),
        patch("app.services.sync_service.GoogleHealthClient.refresh_access_token", new_callable=AsyncMock, return_value="tok"),
        patch("app.services.sync_service.SyncService._fetch_and_store_steps", new_callable=AsyncMock, return_value=1),
        patch("app.services.sync_service.SyncService._fetch_and_store_heart_rate_daily", new_callable=AsyncMock, return_value=0),
        patch("app.services.sync_service.SyncService._fetch_and_store_heart_rate_intraday", new_callable=AsyncMock, return_value=0),
        patch("app.services.sync_service.SyncService._fetch_and_store_sleep_sessions", new_callable=AsyncMock, return_value=0),
        patch("app.services.sync_service.SyncService._fetch_and_store_workout_sessions", new_callable=AsyncMock, return_value=0),
        patch("app.services.sync_service.SyncService._fetch_and_store_weight", new_callable=AsyncMock, return_value=0),
        patch("app.services.sync_service.SyncService._fetch_and_store_body_fat", new_callable=AsyncMock, return_value=0),
        patch("app.services.sync_service.SyncService._compute_rolling_averages", new_callable=AsyncMock),
        patch("app.services.sync_service.encrypt", return_value="enc-new"),
    ):
        result = await SyncService.run_reconcile_all_users()

    assert result["total"] == 3
    assert result["completed"] == 3
    assert result["failed"] == 0


# ---------------------------------------------------------------------------
# /api/sync/reconcile endpoint
# ---------------------------------------------------------------------------

@pytest.fixture
def client():
    from app.main import app
    return TestClient(app, raise_server_exceptions=False)


def test_reconcile_endpoint_requires_secret(client):
    resp = client.post("/api/sync/reconcile")
    assert resp.status_code == 403


def test_reconcile_endpoint_rejects_wrong_secret(client):
    resp = client.post("/api/sync/reconcile", headers={"X-Sync-Secret": "wrong-secret"})
    assert resp.status_code == 403


def test_reconcile_endpoint_accepts_correct_secret(client):
    with patch("app.api.routers.sync.job_queue.enqueue", return_value="job-123") as enq:
        resp = client.post("/api/sync/reconcile", headers={"X-Sync-Secret": "test-sync-secret"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "queued"
    enq.assert_called_once()
    kwargs = enq.call_args.kwargs
    assert kwargs["job_type"] == "reconcile_sweep"
    assert kwargs["dedupe_key"] == "reconcile_sweep"
