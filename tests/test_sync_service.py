import pytest
from unittest.mock import AsyncMock, MagicMock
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
