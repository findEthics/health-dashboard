import json
import pytest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app, raise_server_exceptions=False)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_db_mock(table_data: dict | None = None):
    """Return a Supabase-client mock that returns rows for given table names."""
    table_data = table_data or {}
    db = MagicMock()

    def table_side_effect(name):
        t = MagicMock()
        rows = table_data.get(name, [])
        chain = MagicMock()
        chain.execute.return_value = MagicMock(data=rows)
        # Support full query chain: select→eq→eq→gte→lte→order→execute
        t.select.return_value = chain
        chain.eq.return_value = chain
        chain.gte.return_value = chain
        chain.lte.return_value = chain
        chain.order.return_value = chain
        chain.limit.return_value = chain
        chain.maybe_single.return_value = chain
        return t

    db.table.side_effect = table_side_effect
    return db


def _make_session_mock(user_id="user-123"):
    """Mock get_current_user dependency to return a fake authenticated user."""
    return {"id": user_id, "email": "test@example.com"}


DAILY_ROWS = [
    {
        "metric_date": "2026-05-01",
        "steps_total": 8000,
        "steps_7d_avg": 7500.0,
        "resting_heart_rate_avg": 60.0,
        "heart_rate_avg": 72.0,
        "heart_rate_max": 140.0,
        "sleep_minutes_total": 420,
        "weight_latest": 75.0,
        "weight_7d_avg": 75.2,
    },
    {
        "metric_date": "2026-05-02",
        "steps_total": 10000,
        "steps_7d_avg": 7800.0,
        "resting_heart_rate_avg": 58.0,
        "heart_rate_avg": 70.0,
        "heart_rate_max": 135.0,
        "sleep_minutes_total": 450,
        "weight_latest": 74.8,
        "weight_7d_avg": 75.0,
    },
]

SLEEP_ROWS = [
    {
        "source_id": "s1",
        "title": "Night sleep",
        "start_time": "2026-05-01T23:00:00+00:00",
        "end_time": "2026-05-02T07:00:00+00:00",
        "duration_minutes": 480,
        "summary_json": None,
    },
]

WORKOUT_ROWS = [
    {
        "source_id": "w1",
        "title": "Morning run",
        "start_time": "2026-05-02T07:30:00+00:00",
        "end_time": "2026-05-02T08:00:00+00:00",
        "duration_minutes": 30,
        "summary_json": {"activity_name": "Running"},
    },
]

# ---------------------------------------------------------------------------
# Unauthenticated guard
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("metric", ["steps", "heart", "sleep", "workouts", "weight"])
def test_export_unauthenticated(metric):
    resp = client.get(f"/api/export/{metric}")
    assert resp.status_code == 401


def test_export_unknown_metric():
    from app.api.deps import get_current_user
    app.dependency_overrides[get_current_user] = lambda: _make_session_mock()
    try:
        resp = client.get("/api/export/unknown_metric")
        assert resp.status_code == 404
    finally:
        app.dependency_overrides.pop(get_current_user, None)


# ---------------------------------------------------------------------------
# JSON exports
# ---------------------------------------------------------------------------

def _json_export_test(metric: str, db_mock):
    from app.api.deps import get_current_user, get_db
    app.dependency_overrides[get_current_user] = lambda: _make_session_mock()
    with patch("app.api.routers.export.get_db", return_value=db_mock):
        resp = client.get(f"/api/export/{metric}?format=json&range=7d")
    app.dependency_overrides.pop(get_current_user, None)
    return resp


def test_export_steps_json():
    db = _make_db_mock({"daily_metrics": DAILY_ROWS})
    resp = _json_export_test("steps", db)
    assert resp.status_code == 200
    assert "application/json" in resp.headers["content-type"]
    body = resp.json()
    assert body["metric"] == "steps"
    assert body["record_count"] == 2
    assert body["data"][0]["steps_total"] == 8000
    assert "Content-Disposition" in resp.headers
    assert ".json" in resp.headers["Content-Disposition"]


def test_export_heart_json():
    db = _make_db_mock({"daily_metrics": DAILY_ROWS})
    resp = _json_export_test("heart", db)
    assert resp.status_code == 200
    body = resp.json()
    assert body["metric"] == "heart"
    assert body["data"][0]["resting_hr"] == 60.0


def test_export_sleep_json():
    db = _make_db_mock({"sessions": SLEEP_ROWS})
    resp = _json_export_test("sleep", db)
    assert resp.status_code == 200
    body = resp.json()
    assert body["metric"] == "sleep"
    assert body["data"][0]["duration_hours"] == 8.0


def test_export_workouts_json():
    db = _make_db_mock({"sessions": WORKOUT_ROWS})
    resp = _json_export_test("workouts", db)
    assert resp.status_code == 200
    body = resp.json()
    assert body["metric"] == "workouts"
    assert body["data"][0]["activity"] == "Running"


def test_export_weight_json():
    db = _make_db_mock({"daily_metrics": DAILY_ROWS})
    resp = _json_export_test("weight", db)
    assert resp.status_code == 200
    body = resp.json()
    assert body["metric"] == "weight"
    assert body["data"][0]["weight_kg"] == 75.0


# ---------------------------------------------------------------------------
# CSV exports
# ---------------------------------------------------------------------------

def _csv_export_test(metric: str, db_mock):
    from app.api.deps import get_current_user
    app.dependency_overrides[get_current_user] = lambda: _make_session_mock()
    with patch("app.api.routers.export.get_db", return_value=db_mock):
        resp = client.get(f"/api/export/{metric}?format=csv&range=7d")
    app.dependency_overrides.pop(get_current_user, None)
    return resp


def test_export_steps_csv():
    db = _make_db_mock({"daily_metrics": DAILY_ROWS})
    resp = _csv_export_test("steps", db)
    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]
    assert ".csv" in resp.headers["Content-Disposition"]
    lines = resp.text.splitlines()
    assert lines[0] == "date,steps_total,steps_7d_avg"
    assert "8000" in lines[1]


def test_export_heart_csv():
    db = _make_db_mock({"daily_metrics": DAILY_ROWS})
    resp = _csv_export_test("heart", db)
    assert resp.status_code == 200
    lines = resp.text.splitlines()
    assert lines[0] == "date,resting_hr,avg_hr,max_hr"


def test_export_sleep_csv():
    db = _make_db_mock({"sessions": SLEEP_ROWS})
    resp = _csv_export_test("sleep", db)
    assert resp.status_code == 200
    lines = resp.text.splitlines()
    assert "duration_hours" in lines[0]


def test_export_workouts_csv():
    db = _make_db_mock({"sessions": WORKOUT_ROWS})
    resp = _csv_export_test("workouts", db)
    assert resp.status_code == 200
    lines = resp.text.splitlines()
    assert "activity" in lines[0]
    assert "Running" in lines[1]


def test_export_weight_csv():
    db = _make_db_mock({"daily_metrics": DAILY_ROWS})
    resp = _csv_export_test("weight", db)
    assert resp.status_code == 200
    lines = resp.text.splitlines()
    assert lines[0] == "date,weight_kg,weight_7d_avg_kg"


# ---------------------------------------------------------------------------
# Empty data
# ---------------------------------------------------------------------------

def test_export_empty_returns_empty_csv():
    db = _make_db_mock({"daily_metrics": []})
    resp = _csv_export_test("steps", db)
    assert resp.status_code == 200
    assert resp.text == ""


def test_export_empty_returns_empty_json():
    db = _make_db_mock({"daily_metrics": []})
    resp = _json_export_test("steps", db)
    assert resp.status_code == 200
    assert resp.json()["record_count"] == 0
    assert resp.json()["data"] == []
