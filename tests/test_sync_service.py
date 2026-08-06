import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.sync_service import SyncService


def _make_db():
    upsert_calls = []

    def mock_table(name):
        t = MagicMock()
        def capture_upsert(data, **kwargs):
            upsert_calls.append({"table": name, "data": data})
            return MagicMock(execute=MagicMock(return_value=MagicMock(data=[])))
        t.upsert.side_effect = capture_upsert
        return t

    db = MagicMock()
    db.table.side_effect = mock_table
    db._upsert_calls = upsert_calls
    return db


# ---------------------------------------------------------------------------
# Steps
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fetch_and_store_steps_empty():
    mock_client = MagicMock()
    mock_client.get_steps_daily = AsyncMock(return_value=[])
    mock_db = MagicMock()
    mock_db.table.return_value.upsert.return_value.execute.return_value = MagicMock(data=[])

    count = await SyncService._fetch_and_store_steps(mock_db, mock_client, "user-123", "2024-01-01", "2024-01-31")
    assert count == 0


@pytest.mark.asyncio
async def test_fetch_and_store_steps_with_data():
    mock_client = MagicMock()
    mock_client.get_steps_daily = AsyncMock(return_value=[
        {"date": "2024-01-01", "steps": 8000},
        {"date": "2024-01-02", "steps": 12000},
    ])

    db = _make_db()
    count = await SyncService._fetch_and_store_steps(db, mock_client, "user-123", "2024-01-01", "2024-01-02")
    assert count == 2

    tables_used = [c["table"] for c in db._upsert_calls]
    assert "raw_health_events" in tables_used
    assert "daily_metrics" in tables_used


# ---------------------------------------------------------------------------
# Heart rate daily
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fetch_and_store_heart_rate_daily_empty():
    mock_client = MagicMock()
    mock_client.get_heart_rate_daily = AsyncMock(return_value=[])
    mock_db = MagicMock()
    mock_db.table.return_value.upsert.return_value.execute.return_value = MagicMock(data=[])

    count = await SyncService._fetch_and_store_heart_rate_daily(mock_db, mock_client, "user-123", "2024-01-01", "2024-01-31")
    assert count == 0


@pytest.mark.asyncio
async def test_fetch_and_store_heart_rate_daily_skips_zero_rows():
    """Rows where both hr_avg and hr_resting are 0/missing should be skipped."""
    mock_client = MagicMock()
    mock_client.get_heart_rate_daily = AsyncMock(return_value=[
        {"date": "2024-01-01", "hr_avg": 0.0, "hr_max": 0.0, "hr_resting": 0.0},
    ])
    mock_db = MagicMock()
    mock_db.table.return_value.upsert.return_value.execute.return_value = MagicMock(data=[])

    count = await SyncService._fetch_and_store_heart_rate_daily(mock_db, mock_client, "user-123", "2024-01-01", "2024-01-01")
    assert count == 0


@pytest.mark.asyncio
async def test_fetch_and_store_heart_rate_daily_with_data():
    mock_client = MagicMock()
    mock_client.get_heart_rate_daily = AsyncMock(return_value=[
        {"date": "2024-01-01", "hr_avg": 72.5, "hr_max": 110.0, "hr_resting": 58.0},
        {"date": "2024-01-02", "hr_avg": 68.0, "hr_max": 105.0, "hr_resting": 56.0},
    ])

    db = _make_db()
    count = await SyncService._fetch_and_store_heart_rate_daily(db, mock_client, "user-123", "2024-01-01", "2024-01-02")
    assert count == 2

    tables_used = [c["table"] for c in db._upsert_calls]
    assert "raw_health_events" in tables_used
    assert "daily_metrics" in tables_used

    dm_calls = [c["data"] for c in db._upsert_calls if c["table"] == "daily_metrics"]
    assert dm_calls[0]["heart_rate_avg"] == 72.5
    assert dm_calls[0]["heart_rate_max"] == 110.0
    assert dm_calls[0]["resting_heart_rate_avg"] == 58.0


# ---------------------------------------------------------------------------
# Sleep sessions
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fetch_and_store_sleep_sessions_empty():
    mock_client = MagicMock()
    mock_client.get_sleep_sessions = AsyncMock(return_value=[])
    mock_db = MagicMock()
    mock_db.table.return_value.upsert.return_value.execute.return_value = MagicMock(data=[])

    count = await SyncService._fetch_and_store_sleep_sessions(mock_db, mock_client, "user-123", "2024-01-01", "2024-01-31")
    assert count == 0


@pytest.mark.asyncio
async def test_fetch_and_store_sleep_sessions_skips_missing_times():
    mock_client = MagicMock()
    mock_client.get_sleep_sessions = AsyncMock(return_value=[
        {"id": "s1", "startTime": "", "endTime": "", "duration_minutes": 420.0, "name": "Sleep"},
    ])
    mock_db = MagicMock()
    mock_db.table.return_value.upsert.return_value.execute.return_value = MagicMock(data=[])

    count = await SyncService._fetch_and_store_sleep_sessions(mock_db, mock_client, "user-123", "2024-01-01", "2024-01-01")
    assert count == 0


@pytest.mark.asyncio
async def test_fetch_and_store_sleep_sessions_with_data():
    mock_client = MagicMock()
    mock_client.get_sleep_sessions = AsyncMock(return_value=[
        {
            "id": "sleep-abc",
            "startTime": "2024-01-01T23:00:00Z",
            "endTime": "2024-01-02T07:00:00Z",
            "duration_minutes": 480.0,
            "name": "Sleep",
        },
    ])

    db = _make_db()
    count = await SyncService._fetch_and_store_sleep_sessions(db, mock_client, "user-123", "2024-01-01", "2024-01-02")
    assert count == 1

    tables_used = [c["table"] for c in db._upsert_calls]
    assert "raw_health_events" in tables_used
    assert "sessions" in tables_used
    assert "daily_metrics" in tables_used

    dm_calls = [c["data"] for c in db._upsert_calls if c["table"] == "daily_metrics"]
    assert dm_calls[0]["sleep_minutes_total"] == 480.0
    assert dm_calls[0]["sleep_session_count"] == 1


# ---------------------------------------------------------------------------
# Workout sessions
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fetch_and_store_workout_sessions_empty():
    mock_client = MagicMock()
    mock_client.get_workout_sessions = AsyncMock(return_value=[])
    mock_db = MagicMock()
    mock_db.table.return_value.upsert.return_value.execute.return_value = MagicMock(data=[])

    count = await SyncService._fetch_and_store_workout_sessions(mock_db, mock_client, "user-123", "2024-01-01", "2024-01-31")
    assert count == 0


@pytest.mark.asyncio
async def test_fetch_and_store_workout_sessions_skips_missing_times():
    mock_client = MagicMock()
    mock_client.get_workout_sessions = AsyncMock(return_value=[
        {"id": "w1", "activityType": 8, "name": "Running", "startTime": "", "endTime": "", "duration_minutes": 30.0},
    ])
    mock_db = MagicMock()
    mock_db.table.return_value.upsert.return_value.execute.return_value = MagicMock(data=[])

    count = await SyncService._fetch_and_store_workout_sessions(mock_db, mock_client, "user-123", "2024-01-01", "2024-01-01")
    assert count == 0


@pytest.mark.asyncio
async def test_fetch_and_store_workout_sessions_with_data():
    mock_client = MagicMock()
    mock_client.get_workout_sessions = AsyncMock(return_value=[
        {
            "id": "workout-xyz",
            "activityType": 8,
            "name": "Running",
            "startTime": "2024-01-01T07:00:00Z",
            "endTime": "2024-01-01T07:30:00Z",
            "duration_minutes": 30.0,
        },
    ])

    db = _make_db()
    count = await SyncService._fetch_and_store_workout_sessions(db, mock_client, "user-123", "2024-01-01", "2024-01-01")
    assert count == 1

    tables_used = [c["table"] for c in db._upsert_calls]
    assert "raw_health_events" in tables_used
    assert "sessions" in tables_used
    assert "daily_metrics" in tables_used

    dm_calls = [c["data"] for c in db._upsert_calls if c["table"] == "daily_metrics"]
    assert dm_calls[0]["workout_minutes_total"] == 30.0
    assert dm_calls[0]["workout_count"] == 1


# ---------------------------------------------------------------------------
# Weight
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fetch_and_store_weight_empty():
    mock_client = MagicMock()
    mock_client.get_weight = AsyncMock(return_value=[])
    mock_db = MagicMock()
    mock_db.table.return_value.upsert.return_value.execute.return_value = MagicMock(data=[])

    count = await SyncService._fetch_and_store_weight(mock_db, mock_client, "user-123", "2024-01-01", "2024-01-31")
    assert count == 0


@pytest.mark.asyncio
async def test_fetch_and_store_weight_skips_zero():
    mock_client = MagicMock()
    mock_client.get_weight = AsyncMock(return_value=[
        {"date": "2024-01-01", "weight_kg": 0.0},
    ])
    mock_db = MagicMock()
    mock_db.table.return_value.upsert.return_value.execute.return_value = MagicMock(data=[])

    count = await SyncService._fetch_and_store_weight(mock_db, mock_client, "user-123", "2024-01-01", "2024-01-01")
    assert count == 0


@pytest.mark.asyncio
async def test_fetch_and_store_weight_with_data():
    mock_client = MagicMock()
    mock_client.get_weight = AsyncMock(return_value=[
        {"date": "2024-01-01", "weight_kg": 75.5},
        {"date": "2024-01-02", "weight_kg": 75.3},
    ])

    db = _make_db()
    count = await SyncService._fetch_and_store_weight(db, mock_client, "user-123", "2024-01-01", "2024-01-02")
    assert count == 2

    tables_used = [c["table"] for c in db._upsert_calls]
    assert "raw_health_events" in tables_used
    assert "daily_metrics" in tables_used

    dm_calls = [c["data"] for c in db._upsert_calls if c["table"] == "daily_metrics"]
    assert dm_calls[0]["weight_latest"] == 75.5


# ---------------------------------------------------------------------------
# run_incremental — status and details_json
# ---------------------------------------------------------------------------

def _make_incremental_db(run_id="run-1"):
    """Mock DB for run_incremental: tracks update calls on sync_runs."""
    update_calls = []
    # Track how many times sync_runs has been selected so the first call
    # (last_run lookup, maybe_single) returns None and the second (status
    # check for running lock, maybe_single) also returns None.
    sync_runs_select_count = [0]

    class _UpdateChain:
        def __init__(self, data):
            self._data = data
        def eq(self, *a, **kw):
            return self
        def execute(self):
            update_calls.append(self._data)
            return MagicMock(data=[])

    class _Table:
        def __init__(self, name):
            self.name = name
        def select(self, *a, **kw):
            chain = MagicMock()
            chain.eq.return_value = chain
            chain.order.return_value = chain
            chain.limit.return_value = chain
            chain.maybe_single.return_value = chain
            if self.name == "sync_runs":
                # All select queries on sync_runs (last_run, running-lock check)
                # return no data — we only care about the insert + update path.
                chain.execute.return_value = MagicMock(data=None)
            elif self.name == "oauth_connections":
                chain.execute.return_value = MagicMock(data={
                    "access_token_encrypted": "enc_token",
                    "refresh_token_encrypted": "enc_refresh",
                    "access_token_expires_at": None,
                    "scopes_granted": ["https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly"],
                })
            else:
                chain.execute.return_value = MagicMock(data=None)
            return chain
        def insert(self, data):
            chain = MagicMock()
            chain.execute.return_value = MagicMock(data=[{"id": run_id}])
            return chain
        def update(self, data):
            return _UpdateChain(data)
        def upsert(self, *a, **kw):
            return MagicMock(execute=MagicMock(return_value=MagicMock(data=[])))

    db = MagicMock()
    db.table.side_effect = lambda name: _Table(name)
    db._update_calls = update_calls
    return db


@pytest.mark.asyncio
async def test_run_incremental_all_succeed():
    """All 6 domains succeed → status=completed, details_json shows all success."""
    db = _make_incremental_db()

    with patch("app.services.sync_service.get_db", return_value=db), \
         patch("app.services.sync_service.GoogleHealthClient.refresh_access_token", new_callable=AsyncMock, return_value="token"), \
         patch("app.services.sync_service.encrypt", return_value="enc"), \
         patch.object(SyncService, "_fetch_and_store_steps", new_callable=AsyncMock, return_value=10), \
         patch.object(SyncService, "_fetch_and_store_heart_rate_daily", new_callable=AsyncMock, return_value=5), \
         patch.object(SyncService, "_fetch_and_store_sleep_sessions", new_callable=AsyncMock, return_value=3), \
         patch.object(SyncService, "_fetch_and_store_workout_sessions", new_callable=AsyncMock, return_value=2), \
         patch.object(SyncService, "_fetch_and_store_weight", new_callable=AsyncMock, return_value=1), \
         patch.object(SyncService, "_fetch_and_store_body_fat", new_callable=AsyncMock, return_value=1), \
         patch.object(SyncService, "_compute_rolling_averages", new_callable=AsyncMock):

        result = await SyncService.run_incremental("user-123")

    assert result["status"] == "completed"
    assert result["records_processed"] == 22

    final_update = db._update_calls[-1]
    assert final_update["status"] == "completed"
    details = final_update["details_json"]
    assert details["domains_failed"] == 0
    assert details["domains_succeeded"] == 6
    assert details["total_domains"] == 6
    for domain in ("steps", "heart_rate_daily", "sleep", "workouts", "weight", "body_fat"):
        assert details["domain_results"][domain]["status"] == "success"


@pytest.mark.asyncio
async def test_run_incremental_partial_failure():
    """Some domains fail → status=partial, failed domains recorded in details_json."""
    db = _make_incremental_db()

    with patch("app.services.sync_service.get_db", return_value=db), \
         patch("app.services.sync_service.GoogleHealthClient.refresh_access_token", new_callable=AsyncMock, return_value="token"), \
         patch("app.services.sync_service.encrypt", return_value="enc"), \
         patch.object(SyncService, "_fetch_and_store_steps", new_callable=AsyncMock, return_value=10), \
         patch.object(SyncService, "_fetch_and_store_heart_rate_daily", new_callable=AsyncMock, side_effect=RuntimeError("HR API down")), \
         patch.object(SyncService, "_fetch_and_store_sleep_sessions", new_callable=AsyncMock, return_value=3), \
         patch.object(SyncService, "_fetch_and_store_workout_sessions", new_callable=AsyncMock, side_effect=RuntimeError("Timeout")), \
         patch.object(SyncService, "_fetch_and_store_weight", new_callable=AsyncMock, return_value=1), \
         patch.object(SyncService, "_fetch_and_store_body_fat", new_callable=AsyncMock, return_value=1), \
         patch.object(SyncService, "_compute_rolling_averages", new_callable=AsyncMock):

        result = await SyncService.run_incremental("user-123")

    assert result["status"] == "partial"
    assert result["records_processed"] == 15

    final_update = db._update_calls[-1]
    assert final_update["status"] == "partial"
    details = final_update["details_json"]
    assert details["domains_failed"] == 2
    assert details["domains_succeeded"] == 4
    assert details["domain_results"]["heart_rate_daily"]["status"] == "failed"
    assert "HR API down" in details["domain_results"]["heart_rate_daily"]["error"]
    assert details["domain_results"]["workouts"]["status"] == "failed"
    assert details["domain_results"]["steps"]["status"] == "success"


@pytest.mark.asyncio
async def test_run_incremental_all_domains_fail():
    """All domains fail → status=failed, records_processed=0."""
    db = _make_incremental_db()

    with patch("app.services.sync_service.get_db", return_value=db), \
         patch("app.services.sync_service.GoogleHealthClient.refresh_access_token", new_callable=AsyncMock, return_value="token"), \
         patch("app.services.sync_service.encrypt", return_value="enc"), \
         patch.object(SyncService, "_fetch_and_store_steps", new_callable=AsyncMock, side_effect=RuntimeError("err")), \
         patch.object(SyncService, "_fetch_and_store_heart_rate_daily", new_callable=AsyncMock, side_effect=RuntimeError("err")), \
         patch.object(SyncService, "_fetch_and_store_sleep_sessions", new_callable=AsyncMock, side_effect=RuntimeError("err")), \
         patch.object(SyncService, "_fetch_and_store_workout_sessions", new_callable=AsyncMock, side_effect=RuntimeError("err")), \
         patch.object(SyncService, "_fetch_and_store_weight", new_callable=AsyncMock, side_effect=RuntimeError("err")), \
         patch.object(SyncService, "_fetch_and_store_body_fat", new_callable=AsyncMock, side_effect=RuntimeError("err")), \
         patch.object(SyncService, "_compute_rolling_averages", new_callable=AsyncMock):

        result = await SyncService.run_incremental("user-123")

    assert result["status"] == "failed"
    assert result["records_processed"] == 0

    final_update = db._update_calls[-1]
    assert final_update["status"] == "failed"
    details = final_update["details_json"]
    assert details["domains_failed"] == 6
    assert details["domains_succeeded"] == 0
