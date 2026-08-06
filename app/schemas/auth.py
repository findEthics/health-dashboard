from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class AuthStatusResponse(BaseModel):
    connected: bool
    user_id: Optional[str] = None
    display_name: Optional[str] = None
    email: Optional[str] = None
    scopes_granted: List[str] = []
    last_sync_at: Optional[datetime] = None


class DeleteDataResponse(BaseModel):
    status: str
    deleted: dict


class DeleteAccountResponse(BaseModel):
    status: str
