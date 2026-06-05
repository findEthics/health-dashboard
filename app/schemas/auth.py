from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class AuthStatusResponse(BaseModel):
    """Response model for authentication status."""
    connected: bool
    user_id: Optional[str] = None
    display_name: Optional[str] = None
    email: Optional[str] = None
    scopes_granted: List[str] = []
    last_sync_at: Optional[datetime] = None
