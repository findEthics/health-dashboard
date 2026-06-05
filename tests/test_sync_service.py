import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.sync_service import SyncService

@pytest.mark.asyncio
async def test_fetch_and_store_steps_empty():
    """Should handle empty response from Google gracefully."""
    mock_client = MagicMock()
    mock_client.get_steps_daily = AsyncMock(return_value=[])
    mock_db = MagicMock()
    mock_db.table.return_value.upsert.return_value.execute.return_value = MagicMock(data=[])

    count = await SyncService._fetch_and_store_steps(mock_db, mock_client, "user-123", 0, 1000)
    assert count == 0

@pytest.mark.asyncio
async def test_fetch_and_store_steps_with_data():
    """Should upsert each day's steps to both raw_health_events and daily_metrics."""
    mock_client = MagicMock()
    mock_client.get_steps_daily = AsyncMock(return_value=[
        {"date": "2024-01-01", "steps": 8000},
        {"date": "2024-01-02", "steps": 12000},
    ])

    upsert_calls = []

    def mock_table(name):
        t = MagicMock()
        def capture_upsert(data, **kwargs):
            upsert_calls.append({"table": name, "data": data})
            return MagicMock(execute=MagicMock(return_value=MagicMock(data=[])))
        t.upsert.side_effect = capture_upsert
        return t

    mock_db = MagicMock()
    mock_db.table.side_effect = mock_table

    count = await SyncService._fetch_and_store_steps(mock_db, mock_client, "user-123", 0, 99999)
    assert count == 2

    tables_used = [c["table"] for c in upsert_calls]
    assert "raw_health_events" in tables_used
    assert "daily_metrics" in tables_used
