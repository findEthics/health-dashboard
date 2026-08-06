from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel


class SyncRunResponse(BaseModel):
    """Response model for a single sync run."""
    id: str
    sync_type: str
    status: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    records_processed: int
    error_message: Optional[str] = None
    window_start: Optional[datetime] = None
    window_end: Optional[datetime] = None
    details_json: Optional[dict[str, Any]] = None


class SyncStatusResponse(BaseModel):
    """Response model for overall sync status."""
    last_successful_sync: Optional[datetime] = None
    next_scheduled_sync: Optional[datetime] = None
    current_run: Optional[SyncRunResponse] = None
    recent_runs: List[SyncRunResponse] = []
