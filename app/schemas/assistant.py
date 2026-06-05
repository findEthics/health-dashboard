from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class AssistantChatRequest(BaseModel):
    """Request model for assistant chat endpoint."""
    message: str
    context_range_days: int = 30


class AssistantChartRequest(BaseModel):
    """Request model for assistant chart explanation endpoint."""
    chart_type: str
    date_range_start: str
    date_range_end: str
    chart_data: dict


class AssistantResponse(BaseModel):
    """Response model for assistant endpoints."""
    output: str
    model_name: str
    context_summary: dict
    run_id: str
    created_at: datetime
