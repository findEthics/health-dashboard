"""Reliability tests for sync queue, OAuth lifecycle, chunked catch-up, status & health."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.services import job_queue, sync_jobs, worker
from app.services.encryption import encrypt
from app.services.exceptions import TokenRefreshError
from app.services.sync_service import SyncService


def _chain_db(tables: dict[str, MagicMock]) -> MagicMock:
    db = MagicMock()
    db.table.side_effect = lambda name: tables[name]
    return db


# ---------------------------------------------------------------------------
# T2: Queue config, sweep filtering, wake-on-dedupe, retry semantics, timeout
# ---------------------------------------------------------------------------


def test_config_job_queue_name_default_and_override(monkeypatch):
    assert get_settings().job_queue_name == "default"
    monkeypatch.setenv("JOB_QUEUE_NAME", "local-dev")
    get_settings.cache_clear()
    assert get_settings().job_queue_name == "local-dev"


@pytest.mark.asyncio
async def test_get_syncable_active_users_excludes_error_and_revoked():
    users_tbl = MagicMock()
    users_tbl.select.return_value.eq.return_value.execute.return_value = MagicMock(
        data=[{"id": "u-active"}, {"id": "u-error"}, {"id": "u-revoked"}, {"id": "u-none"}]
    )
    conns_tbl = MagicMock()
    (
        conns_tbl.select.return_value.eq.return_value.eq.return_value.execute.return_value
    ) = MagicMock(data=[{"user_id": "u-active"}])

    db = _chain_db({"users": users_tbl, "oauth_connections": conns_tbl})
    result = await SyncService.get_syncable_active_users(db)
    assert result == [{"id": "u-active"}]


@pytest.mark.asyncio
async def test_sweeps_enqueue_only_syncable_active_users_on_configured_queue(monkeypatch):
    monkeypatch.setenv("JOB_QUEUE_NAME", "local-dev")
    get_settings.cache_clear()

    users_tbl = MagicMock()
    users_tbl.select.return_value.eq.return_value.execute.return_value = MagicMock(
        data=[{"id": "u-active"}, {"id": "u-error"}]
    )
    conns_tbl = MagicMock()
    (
        conns_tbl.select.return_value.eq.return_value.eq.return_value.execute.return_value
    ) = MagicMock(data=[{"user_id": "u-active"}])
    db = _chain_db({"users": users_tbl, "oauth_connections": conns_tbl})

    with (
        patch("app.services.sync_jobs.get_db", return_value=db),
        patch("app.services.sync_jobs.job_queue.enqueue") as mock_enqueue,
    ):
        await sync_jobs.handle_incremental_sweep({})
        await sync_jobs.handle_reconcile_sweep({})

    assert mock_enqueue.call_count == 2
    inc_call, rec_call = mock_enqueue.call_args_list
    assert inc_call.kwargs["queue"] == "local-dev"
    assert inc_call.kwargs["payload"] == {"user_id": "u-active"}
    assert inc_call.kwargs["dedupe_key"] == "incremental:u-active"
    assert rec_call.kwargs["queue"] == "local-dev"
    assert rec_call.kwargs["payload"] == {"user_id": "u-active"}
    assert rec_call.kwargs["dedupe_key"] == "reconcile:u-active"


def test_job_queue_enqueue_wake_existing_resets_pending_job():
    db = MagicMock()
    tbl = MagicMock()
    db.table.return_value = tbl
    tbl.insert.return_value.execute.side_effect = RuntimeError(
        'duplicate key value violates unique constraint "idx_job_queue_dedupe" (23505)'
    )
    update_chain = tbl.update.return_value
    update_chain.eq.return_value = update_chain
    update_chain.execute.return_value = MagicMock(data=[{"id": "job-1"}])

    with patch("app.services.job_queue.get_db", return_value=db):
        res = job_queue.enqueue(
            queue="default",
            job_type="incremental_sync",
            payload={"user_id": "u1", "lookback_days": 60},
            dedupe_key="incremental:u1",
            wake_existing=True,
        )

    assert res is None
    tbl.update.assert_called_once()
    update_data = tbl.update.call_args.args[0]
    assert update_data["attempts"] == 0
    assert update_data["last_error"] is None
    assert "run_at" in update_data
    assert update_data["payload_json"] == {"user_id": "u1", "lookback_days": 60}
    eq_calls = [c.args for c in update_chain.eq.call_args_list]
    assert ("queue", "default") in eq_calls
    assert ("dedupe_key", "incremental:u1") in eq_calls
    assert ("status", "pending") in eq_calls


def test_job_queue_enqueue_wake_existing_preserves_and_upgrades_lookback_days():
    def _run_wake(existing_payload: dict | None, new_payload: dict) -> dict:
        db = MagicMock()
        tbl = MagicMock()
        db.table.return_value = tbl
        tbl.insert.return_value.execute.side_effect = RuntimeError("23505 duplicate key")

        select_chain = tbl.select.return_value
        select_chain.eq.return_value = select_chain
        select_chain.limit.return_value = select_chain
        select_chain.execute.return_value = MagicMock(
            data=[{"payload_json": existing_payload}] if existing_payload is not None else []
        )

        update_chain = tbl.update.return_value
        update_chain.eq.return_value = update_chain
        update_chain.execute.return_value = MagicMock(data=[{"id": "job-1"}])

        with patch("app.services.job_queue.get_db", return_value=db):
            res = job_queue.enqueue(
                queue="default",
                job_type="incremental_sync",
                payload=new_payload,
                dedupe_key="incremental:u1",
                wake_existing=True,
            )
        assert res is None
        return tbl.update.call_args.args[0]["payload_json"]

    # (a) Ordinary sync waking a queued 60-day backfill preserves lookback_days=60
    merged_a = _run_wake({"user_id": "u1", "lookback_days": 60}, {"user_id": "u1"})
    assert merged_a == {"user_id": "u1", "lookback_days": 60}

    # (b) 90-day backfill waking a queued 30-day backfill upgrades to 90
    merged_b = _run_wake(
        {"user_id": "u1", "lookback_days": 30},
        {"user_id": "u1", "lookback_days": 90},
    )
    assert merged_b == {"user_id": "u1", "lookback_days": 90}

    # (c) No pending row found (e.g. currently running) handles empty result cleanly
    merged_c = _run_wake(None, {"user_id": "u1"})
    assert merged_c == {"user_id": "u1"}


def test_job_queue_enqueue_without_wake_does_not_update_on_dedupe():
    db = MagicMock()
    tbl = MagicMock()
    db.table.return_value = tbl
    tbl.insert.return_value.execute.side_effect = RuntimeError("23505 duplicate key")

    with patch("app.services.job_queue.get_db", return_value=db):
        res = job_queue.enqueue(
            queue="default",
            job_type="incremental_sync",
            payload={"user_id": "u1"},
            dedupe_key="incremental:u1",
        )

    assert res is None
    tbl.update.assert_not_called()


def test_trigger_sync_wakes_existing_and_uses_configured_queue(monkeypatch):
    from app.main import app

    monkeypatch.setenv("JOB_QUEUE_NAME", "local-dev")
    get_settings.cache_clear()

    db = MagicMock()
    db.table.return_value.select.return_value.eq.return_value.eq.return_value.eq.return_value.maybe_single.return_value.execute.return_value = MagicMock(
        data={"id": "conn-1"}
    )

    async def fake_user(_req):
        return {"id": "u1"}

    app.dependency_overrides.clear()
    with (
        patch("app.api.routers.sync.get_current_user", side_effect=fake_user),
        patch("app.api.routers.sync.get_db", return_value=db),
        patch("app.api.routers.sync.job_queue.enqueue", return_value=None) as mock_enq,
    ):
        client = TestClient(app)
        resp = client.post("/api/sync/run")

    assert resp.status_code == 200
    assert resp.json()["status"] == "queued"
    mock_enq.assert_called_once()
    assert mock_enq.call_args.kwargs["queue"] == "local-dev"
    assert mock_enq.call_args.kwargs["wake_existing"] is True


def test_auth_callback_reconnect_wakes_existing_job(monkeypatch):
    from app.main import app

    monkeypatch.setenv("JOB_QUEUE_NAME", "local-dev")
    get_settings.cache_clear()

    old = encrypt("old-refresh")

    class Resp:
        status_code = 200

        def __init__(self, d):
            self.d = d

        def json(self):
            return self.d

    class Provider:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            pass

        async def post(self, *a, **k):
            return Resp({"access_token": "tok", "expires_in": 3600})

        async def get(self, *a, **k):
            return Resp({"id": "sub", "email": "owner@example.com", "verified_email": True})

    tables = {n: MagicMock() for n in ["users", "oauth_connections", "app_sessions"]}
    tables["users"].update.return_value.eq.return_value.execute.return_value.data = [
        {"id": "owner"}
    ]
    tables[
        "oauth_connections"
    ].select.return_value.eq.return_value.eq.return_value.maybe_single.return_value.execute.return_value.data = {
        "id": "c1",
        "refresh_token_encrypted": old,
    }
    db = _chain_db(tables)

    with (
        patch("app.api.routers.auth.httpx.AsyncClient", return_value=Provider()),
        patch("app.api.routers.auth.get_db", return_value=db),
        patch("app.services.ownership.admits_google_identity", return_value=True),
        patch("app.services.job_queue.enqueue") as mock_enq,
    ):
        client = TestClient(app)
        client.cookies.set("oauth_state", "state")
        client.cookies.set("oauth_code_verifier", "v")
        resp = client.get("/api/auth/google/callback?code=c&state=state", follow_redirects=False)

    assert resp.status_code == 307
    mock_enq.assert_called_once()
    assert mock_enq.call_args.kwargs["queue"] == "local-dev"
    assert mock_enq.call_args.kwargs["wake_existing"] is True


@pytest.mark.asyncio
async def test_handle_incremental_sync_retry_vs_permanent():
    with patch.object(
        SyncService,
        "run_incremental",
        new_callable=AsyncMock,
        return_value={"run_id": "r1", "status": "failed"},
    ):
        with pytest.raises(RuntimeError):
            await sync_jobs.handle_incremental_sync({"user_id": "u1"})

    for ok_status in ("completed", "partial"):
        with patch.object(
            SyncService,
            "run_incremental",
            new_callable=AsyncMock,
            return_value={"run_id": "r1", "status": ok_status},
        ):
            await sync_jobs.handle_incremental_sync({"user_id": "u1"})

    for perm_exc in (
        TokenRefreshError("invalid_grant", is_permanent=True),
        ValueError("Missing Google Health scopes — re-auth required"),
    ):
        with patch.object(
            SyncService, "run_incremental", new_callable=AsyncMock, side_effect=perm_exc
        ):
            await sync_jobs.handle_incremental_sync({"user_id": "u1"})


@pytest.mark.asyncio
async def test_handle_reconcile_user_runs_only_target_user():
    with (
        patch.object(
            SyncService,
            "run_reconcile_for_user",
            new_callable=AsyncMock,
            return_value={"status": "completed"},
        ) as for_user,
        patch.object(SyncService, "run_reconcile_all_users", new_callable=AsyncMock) as all_users,
    ):
        await sync_jobs.handle_reconcile_user({"user_id": "u-target"})

    for_user.assert_awaited_once_with("u-target")
    all_users.assert_not_awaited()


@pytest.mark.asyncio
async def test_worker_fails_job_on_timeout(monkeypatch):
    async def slow_handler(_payload):
        await asyncio.sleep(5)

    monkeypatch.setattr(worker, "_handlers", {"incremental_sync": slow_handler})
    monkeypatch.setattr(worker, "DEFAULT_JOB_TIMEOUT_SECONDS", 0.05)

    with (
        patch("app.services.worker.job_queue.heartbeat", return_value=True),
        patch("app.services.worker.job_queue.complete") as mock_complete,
        patch("app.services.worker.job_queue.fail") as mock_fail,
    ):
        await worker._run_one_job(
            {
                "id": "job-99",
                "job_type": "incremental_sync",
                "attempts": 1,
                "payload_json": {"user_id": "u1"},
            }
        )

    mock_complete.assert_not_called()
    mock_fail.assert_called_once()
    assert mock_fail.call_args.args[0] == "job-99"
    assert "timed out" in mock_fail.call_args.args[1].lower()


# ---------------------------------------------------------------------------
# T3: OAuth token reuse, rotation, 401 retry, safe diagnostics, RemoteProtocolError
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_valid_access_token_reused_without_refresh():
    from datetime import datetime, timedelta, timezone

    future_exp = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
    cached_enc = encrypt("cached-access-token")

    conn_row = {
        "access_token_encrypted": cached_enc,
        "refresh_token_encrypted": encrypt("refresh-tok"),
        "access_token_expires_at": future_exp,
        "scopes_granted": [
            "https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly"
        ],
    }

    sync_runs_tbl = MagicMock()
    sync_runs_tbl.select.return_value.eq.return_value.eq.return_value.order.return_value.limit.return_value.maybe_single.return_value.execute.return_value = MagicMock(
        data=None
    )
    sync_runs_tbl.insert.return_value.execute.return_value = MagicMock(data=[{"id": "run-reuse"}])
    sync_runs_tbl.update.return_value.eq.return_value.execute.return_value = MagicMock(data=[])

    conns_tbl = MagicMock()
    conns_tbl.select.return_value.eq.return_value.eq.return_value.eq.return_value.maybe_single.return_value.execute.return_value = MagicMock(
        data=conn_row
    )
    conns_tbl.update.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock(
        data=[]
    )

    dm_tbl = MagicMock()
    dm_tbl.select.return_value.eq.return_value.order.return_value.execute.return_value = MagicMock(
        data=[]
    )

    db = _chain_db(
        {
            "sync_runs": sync_runs_tbl,
            "oauth_connections": conns_tbl,
            "daily_metrics": dm_tbl,
        }
    )

    captured_tokens: list[str] = []

    async def fake_steps(_db, client, _uid, _s, _e):
        captured_tokens.append(client.access_token)
        return 1

    with (
        patch("app.services.sync_service.get_db", return_value=db),
        patch(
            "app.services.google_fitness_client.GoogleHealthClient.refresh_access_token_details",
            new_callable=AsyncMock,
        ) as mock_refresh,
        patch.object(SyncService, "_fetch_and_store_steps", side_effect=fake_steps),
        patch.object(
            SyncService, "_fetch_and_store_heart_rate_daily", new_callable=AsyncMock, return_value=0
        ),
        patch.object(
            SyncService, "_fetch_and_store_sleep_sessions", new_callable=AsyncMock, return_value=0
        ),
        patch.object(
            SyncService, "_fetch_and_store_workout_sessions", new_callable=AsyncMock, return_value=0
        ),
        patch.object(
            SyncService, "_fetch_and_store_weight", new_callable=AsyncMock, return_value=0
        ),
        patch.object(
            SyncService, "_fetch_and_store_body_fat", new_callable=AsyncMock, return_value=0
        ),
        patch.object(SyncService, "_compute_rolling_averages", new_callable=AsyncMock),
    ):
        res = await SyncService.run_incremental("u1")

    assert res["status"] == "completed"
    mock_refresh.assert_not_awaited()
    assert captured_tokens == ["cached-access-token"]


@pytest.mark.asyncio
async def test_expired_token_refreshes_and_persists_expires_at_and_rotated_refresh():
    from datetime import datetime, timedelta, timezone

    from app.services.encryption import decrypt
    from app.services.google_fitness_client import GoogleHealthClient, RefreshedToken

    past_exp = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    conn_row = {
        "access_token_encrypted": encrypt("old-access"),
        "refresh_token_encrypted": encrypt("old-refresh"),
        "access_token_expires_at": past_exp,
    }
    conns_tbl = MagicMock()
    conns_tbl.update.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock(
        data=[]
    )
    db = _chain_db({"oauth_connections": conns_tbl})

    with patch.object(
        GoogleHealthClient,
        "refresh_access_token_details",
        new_callable=AsyncMock,
        return_value=RefreshedToken(
            access_token="fresh-access",
            expires_in=3600,
            refresh_token="rotated-refresh",
        ),
    ):
        tok = await SyncService._get_valid_access_token(db, "u1", conn_row)

    assert tok == "fresh-access"
    update_data = conns_tbl.update.call_args.args[0]
    assert decrypt(update_data["access_token_encrypted"]) == "fresh-access"
    assert decrypt(update_data["refresh_token_encrypted"]) == "rotated-refresh"
    assert "access_token_expires_at" in update_data
    exp_dt = datetime.fromisoformat(update_data["access_token_expires_at"])
    assert exp_dt > datetime.now(timezone.utc) + timedelta(minutes=50)


@pytest.mark.asyncio
async def test_401_triggers_single_refresh_and_retry():
    import httpx

    from app.services.google_fitness_client import GoogleHealthClient

    seen_auth_headers: list[str] = []

    async def fake_post(url, json=None, headers=None):
        seen_auth_headers.append((headers or {}).get("Authorization", ""))
        req = httpx.Request("POST", url)
        if len(seen_auth_headers) == 1:
            return httpx.Response(401, json={"error": {"status": "UNAUTHENTICATED"}}, request=req)
        return httpx.Response(200, json={"rollupDataPoints": []}, request=req)

    mock_http = MagicMock()
    mock_http.__aenter__ = AsyncMock(return_value=mock_http)
    mock_http.__aexit__ = AsyncMock(return_value=None)
    mock_http.post = AsyncMock(side_effect=fake_post)

    refresh_cb = AsyncMock(return_value="fresh-tok")
    client = GoogleHealthClient("stale-tok", refresh_callback=refresh_cb)

    with patch("app.services.google_fitness_client.httpx.AsyncClient", return_value=mock_http):
        steps = await client.get_steps_daily("2026-12-01", "2026-12-02")

    assert steps == []
    refresh_cb.assert_awaited_once()
    assert seen_auth_headers == ["Bearer stale-tok", "Bearer fresh-tok"]


def test_log_4xx_diagnostic_redacts_secrets(caplog):
    import logging

    import httpx

    from app.services.google_fitness_client import _log_4xx_diagnostic

    req = httpx.Request(
        "POST",
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": "cid",
            "client_secret": "SUPER_SECRET_VALUE",
            "refresh_token": "SECRET_REFRESH_TOKEN",
            "grant_type": "refresh_token",
        },
    )
    resp = httpx.Response(
        400,
        json={"error": "invalid_grant", "access_token": "LEAKED_ACCESS_TOK"},
        request=req,
    )

    with caplog.at_level(logging.ERROR):
        _log_4xx_diagnostic(resp)

    assert "SUPER_SECRET_VALUE" not in caplog.text
    assert "SECRET_REFRESH_TOKEN" not in caplog.text
    assert "LEAKED_ACCESS_TOK" not in caplog.text


def test_format_http_error_extracts_google_json_error():
    import httpx

    from app.services.google_fitness_client import _format_http_error

    req = httpx.Request("POST", "https://health.googleapis.com/v4/users/me/dataTypes/steps")
    resp = httpx.Response(
        403,
        json={
            "error": {
                "code": 403,
                "status": "PERMISSION_DENIED",
                "message": "Request had insufficient authentication scopes.",
            }
        },
        request=req,
    )
    exc = httpx.HTTPStatusError("Client error '403 Forbidden'", request=req, response=resp)
    formatted = _format_http_error(exc)
    assert "403" in formatted
    assert "PERMISSION_DENIED" in formatted
    assert "insufficient authentication scopes" in formatted
    assert len(formatted) <= 300


@pytest.mark.asyncio
async def test_with_retry_retries_remote_protocol_error():
    import httpx

    from app.services.google_fitness_client import _with_retry

    req = httpx.Request(
        "GET", "https://health.googleapis.com/v4/users/me/dataTypes/sleep/dataPoints"
    )
    fn = AsyncMock(
        side_effect=[
            httpx.RemoteProtocolError(
                "<ConnectionTerminated error_code:0, last_stream_id:19999>", request=req
            ),
            httpx.Response(200, json={"dataPoints": []}, request=req),
        ]
    )
    with patch("app.services.google_fitness_client.asyncio.sleep", new_callable=AsyncMock):
        resp = await _with_retry(fn)

    assert resp.status_code == 200
    assert fn.await_count == 2


# ---------------------------------------------------------------------------
# T4: Chunked 180-day gap catch-up & optional lookback_days on /api/sync/run
# ---------------------------------------------------------------------------


def test_iter_date_chunks_splits_into_30_day_slices():
    from datetime import date

    from app.services.sync_service import _iter_date_chunks

    chunks_45 = list(_iter_date_chunks(date(2026, 11, 1), date(2026, 12, 15), chunk_days=30))
    assert chunks_45 == [
        ("2026-11-01", "2026-11-30"),
        ("2026-12-01", "2026-12-15"),
    ]

    chunks_180 = list(_iter_date_chunks(date(2026, 7, 1), date(2026, 12, 27), chunk_days=30))
    assert len(chunks_180) == 6
    assert chunks_180[0][0] == "2026-07-01"
    assert chunks_180[-1][1] == "2026-12-27"
    for s, e in chunks_180:
        d_s = date.fromisoformat(s)
        d_e = date.fromisoformat(e)
        assert 0 <= (d_e - d_s).days < 30


@pytest.mark.asyncio
async def test_run_incremental_auto_catchup_up_to_180_days_in_chunks():
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    old_completed = (now - timedelta(days=50)).isoformat()

    sync_runs_tbl = MagicMock()
    sync_runs_tbl.select.return_value.eq.return_value.eq.return_value.order.return_value.limit.return_value.maybe_single.return_value.execute.return_value = MagicMock(
        data={"completed_at": old_completed}
    )
    sync_runs_tbl.insert.return_value.execute.return_value = MagicMock(data=[{"id": "run-gap"}])
    sync_runs_tbl.update.return_value.eq.return_value.execute.return_value = MagicMock(data=[])

    conns_tbl = MagicMock()
    conns_tbl.select.return_value.eq.return_value.eq.return_value.eq.return_value.maybe_single.return_value.execute.return_value = MagicMock(
        data={
            "access_token_encrypted": encrypt("tok"),
            "refresh_token_encrypted": encrypt("rt"),
            "access_token_expires_at": (now + timedelta(minutes=30)).isoformat(),
            "scopes_granted": [
                "https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly"
            ],
        }
    )
    dm_tbl = MagicMock()
    dm_tbl.select.return_value.eq.return_value.order.return_value.execute.return_value = MagicMock(
        data=[]
    )
    db = _chain_db(
        {"sync_runs": sync_runs_tbl, "oauth_connections": conns_tbl, "daily_metrics": dm_tbl}
    )

    step_ranges: list[tuple[str, str]] = []

    async def fake_steps(_db, _client, _uid, start_d, end_d):
        step_ranges.append((start_d, end_d))
        return 5

    with (
        patch("app.services.sync_service.get_db", return_value=db),
        patch.object(SyncService, "_fetch_and_store_steps", side_effect=fake_steps),
        patch.object(
            SyncService, "_fetch_and_store_heart_rate_daily", new_callable=AsyncMock, return_value=0
        ),
        patch.object(
            SyncService, "_fetch_and_store_sleep_sessions", new_callable=AsyncMock, return_value=0
        ),
        patch.object(
            SyncService, "_fetch_and_store_workout_sessions", new_callable=AsyncMock, return_value=0
        ),
        patch.object(
            SyncService, "_fetch_and_store_weight", new_callable=AsyncMock, return_value=0
        ),
        patch.object(
            SyncService, "_fetch_and_store_body_fat", new_callable=AsyncMock, return_value=0
        ),
        patch.object(SyncService, "_compute_rolling_averages", new_callable=AsyncMock),
    ):
        res = await SyncService.run_incremental("u1")

    assert res["status"] == "completed"
    # 50d + 7d overlap = 57d -> 2 chunks (<=30d each), total 10 records
    assert len(step_ranges) == 2
    assert res["records_processed"] == 10


def test_sync_run_endpoint_accepts_empty_and_lookback_days_and_validates():
    from app.main import app

    db = MagicMock()
    db.table.return_value.select.return_value.eq.return_value.eq.return_value.eq.return_value.maybe_single.return_value.execute.return_value = MagicMock(
        data={"id": "conn-1"}
    )

    async def fake_user(_req):
        return {"id": "u1"}

    app.dependency_overrides.clear()
    with (
        patch("app.api.routers.sync.get_current_user", side_effect=fake_user),
        patch("app.api.routers.sync.get_db", return_value=db),
        patch("app.api.routers.sync.job_queue.enqueue", return_value="j1") as mock_enq,
    ):
        client = TestClient(app)

        r_empty = client.post("/api/sync/run")
        assert r_empty.status_code == 200
        assert mock_enq.call_args.kwargs["payload"] == {"user_id": "u1"}

        r_60 = client.post("/api/sync/run", json={"lookback_days": 60})
        assert r_60.status_code == 200
        assert mock_enq.call_args.kwargs["payload"] == {"user_id": "u1", "lookback_days": 60}

        r_zero = client.post("/api/sync/run", json={"lookback_days": 0})
        assert r_zero.status_code == 422

        r_huge = client.post("/api/sync/run", json={"lookback_days": 999})
        assert r_huge.status_code == 422


@pytest.mark.asyncio
async def test_handle_incremental_sync_forwards_lookback_days():
    with patch.object(
        SyncService,
        "run_incremental",
        new_callable=AsyncMock,
        return_value={"run_id": "r1", "status": "completed"},
    ) as mock_inc:
        await sync_jobs.handle_incremental_sync({"user_id": "u1", "lookback_days": 60})

    mock_inc.assert_awaited_once_with("u1", lookback_days=60)


# ---------------------------------------------------------------------------
# T5: Enriched GET /api/sync/status & GET /api/health
# ---------------------------------------------------------------------------


def _sync_status_db(
    *,
    latest_run=None,
    latest_completed=None,
    oauth_conn=None,
    pending_job=None,
):
    class _SyncRunsTbl:
        def select(self, *cols, **kwargs):
            chain = MagicMock()
            eq_calls = []

            def eq(col, val):
                eq_calls.append((col, val))
                return chain

            chain.eq.side_effect = eq
            chain.order.return_value = chain
            chain.limit.return_value = chain
            chain.maybe_single.return_value = chain

            def execute():
                if ("status", "completed") in eq_calls:
                    return MagicMock(data=latest_completed)
                return MagicMock(data=latest_run)

            chain.execute.side_effect = execute
            return chain

    class _OAuthTbl:
        def select(self, *cols, **kwargs):
            chain = MagicMock()
            chain.eq.return_value = chain
            chain.maybe_single.return_value = chain
            chain.execute.return_value = MagicMock(data=oauth_conn)
            return chain

    class _JobQueueTbl:
        def select(self, *cols, **kwargs):
            chain = MagicMock()
            chain.eq.return_value = chain
            chain.in_.return_value = chain
            chain.order.return_value = chain
            chain.limit.return_value = chain
            chain.maybe_single.return_value = chain
            chain.execute.return_value = MagicMock(data=pending_job)
            return chain

    db = MagicMock()
    tables = {
        "sync_runs": _SyncRunsTbl(),
        "oauth_connections": _OAuthTbl(),
        "job_queue": _JobQueueTbl(),
    }
    db.table.side_effect = lambda name: tables[name]
    return db


def test_sync_status_enriched_active_and_failed_latest_run():
    from app.api.deps import get_current_user
    from app.main import app

    now = datetime.now(timezone.utc)
    db = _sync_status_db(
        latest_run={
            "id": "r-fail",
            "sync_type": "scheduled_incremental",
            "status": "failed",
            "started_at": now.isoformat(),
            "completed_at": now.isoformat(),
            "records_processed": 0,
            "error_message": "Token refresh failed",
            "window_start": None,
            "window_end": None,
            "details_json": None,
        },
        latest_completed={"completed_at": "2026-12-28T10:00:00+00:00"},
        oauth_conn={
            "status": "error",
            "updated_at": (now - timedelta(days=7)).isoformat(),
            "created_at": (now - timedelta(days=14)).isoformat(),
        },
        pending_job=None,
    )

    app.dependency_overrides[get_current_user] = lambda: {"id": "u1"}
    try:
        with patch("app.api.routers.sync.get_db", return_value=db):
            client = TestClient(app)
            resp = client.get("/api/sync/status")
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "failed"
    assert body["last_run"]["id"] == "r-fail"
    assert body["connection_status"] == "error"
    assert body["last_successful_sync_at"] == "2026-12-28T10:00:00+00:00"
    assert body["pending_job"] is None
    assert body["token_age_days"] is None


def test_sync_status_enriched_active_with_pending_job_and_token_age():
    from app.api.deps import get_current_user
    from app.main import app

    now = datetime.now(timezone.utc)
    db = _sync_status_db(
        latest_run={
            "id": "r-ok",
            "sync_type": "scheduled_incremental",
            "status": "completed",
            "started_at": "2026-12-29T07:59:00+00:00",
            "completed_at": "2026-12-29T08:00:00+00:00",
            "records_processed": 12,
            "error_message": None,
            "window_start": None,
            "window_end": None,
            "details_json": None,
        },
        oauth_conn={
            "status": "active",
            "updated_at": (now - timedelta(days=6, hours=1)).isoformat(),
            "created_at": (now - timedelta(days=20)).isoformat(),
        },
        pending_job={
            "status": "pending",
            "attempts": 1,
            "run_at": "2026-12-29T09:00:00+00:00",
        },
    )

    app.dependency_overrides[get_current_user] = lambda: {"id": "u1"}
    try:
        with patch("app.api.routers.sync.get_db", return_value=db):
            client = TestClient(app)
            resp = client.get("/api/sync/status")
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "completed"
    assert body["connection_status"] == "active"
    assert body["last_successful_sync_at"] == "2026-12-29T08:00:00+00:00"
    assert body["pending_job"] == {
        "status": "pending",
        "attempts": 1,
        "run_at": "2026-12-29T09:00:00+00:00",
    }
    assert body["token_age_days"] == 6


def test_sync_status_missing_connection_and_never_synced():
    from app.api.deps import get_current_user
    from app.main import app

    db = _sync_status_db()

    app.dependency_overrides[get_current_user] = lambda: {"id": "u1"}
    try:
        with patch("app.api.routers.sync.get_db", return_value=db):
            client = TestClient(app)
            resp = client.get("/api/sync/status")
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "never_synced"
    assert body["last_run"] is None
    assert body["connection_status"] == "missing"
    assert body["last_successful_sync_at"] is None
    assert body["pending_job"] is None
    assert body["token_age_days"] is None


def test_health_endpoint_ok_and_degraded_503():
    from app.main import app

    ok_db = MagicMock()
    ok_db.table.return_value.select.return_value.limit.return_value.execute.return_value = (
        MagicMock(data=[{"id": "j1"}])
    )
    bad_db = MagicMock()
    bad_db.table.return_value.select.return_value.limit.return_value.execute.side_effect = (
        RuntimeError("db down")
    )

    running_task = MagicMock()
    running_task.done.return_value = False
    stopped_task = MagicMock()
    stopped_task.done.return_value = True

    client = TestClient(app)

    # Healthy
    app.state.worker_task = running_task
    with patch("app.main.get_db", return_value=ok_db):
        r_ok = client.get("/api/health")
    assert r_ok.status_code == 200
    assert r_ok.json() == {"status": "ok", "db": "ok", "worker": "running"}

    # Worker stopped -> 503
    app.state.worker_task = stopped_task
    with patch("app.main.get_db", return_value=ok_db):
        r_worker_down = client.get("/api/health")
    assert r_worker_down.status_code == 503
    assert r_worker_down.json()["status"] == "degraded"
    assert r_worker_down.json()["worker"] == "stopped"

    # DB failure -> 503
    app.state.worker_task = running_task
    with patch("app.main.get_db", return_value=bad_db):
        r_db_down = client.get("/api/health")
    assert r_db_down.status_code == 503
    assert r_db_down.json()["status"] == "degraded"
    assert r_db_down.json()["db"] == "error"
