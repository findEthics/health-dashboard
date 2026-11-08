from datetime import date
from unittest.mock import MagicMock, patch
from app.api.routers import mcp_coach


def test_recent_calendar_coverage_zero_missing_and_future():
    rows = [
        {"metric_date": "2026-11-09", "steps_total": 99},
        {"metric_date": "2026-11-08", "steps_total": 0},
        {"metric_date": "2026-11-07", "steps_total": None, "resting_heart_rate_avg": 60},
        {"metric_date": "2026-11-01", "steps_total": 100},
    ]
    status = mcp_coach._coverage_status(rows, date(2026, 11, 8))
    assert status['latest_metric_date'] == '2026-11-08'
    assert status['days_with_data_last_7'] == 2
    assert status['coverage_by_metric_last_7']['steps'] == 1
    assert status['coverage_by_metric_last_7']['sleep'] == 0


def test_stale_rows_do_not_count_as_last_seven_days():
    status = mcp_coach._coverage_status([
        {"metric_date": "2026-10-21", "steps_total": 100},
    ], date(2026, 11, 8))
    assert status['days_behind'] == 18
    assert status['days_with_data_last_7'] == 0
    assert not status['fresh_enough_for_current_coaching']


def test_nonowner_token_is_rejected_even_if_not_revoked():
    db = MagicMock()
    db.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value.data = {
        'id': 't1', 'user_id': 'other', 'revoked_at': None}
    with patch.object(mcp_coach, 'get_db', return_value=db), patch(
        'app.services.ownership.is_owner', return_value=False):
        assert mcp_coach.resolve_token('hc_test') is None
