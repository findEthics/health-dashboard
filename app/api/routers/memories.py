from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import get_current_user, get_db

router = APIRouter(prefix="/api/user", tags=["memories"])


class Memory(BaseModel):
    id: str
    content: str
    category: str
    source: str
    created_at: datetime


class MemoryCreate(BaseModel):
    content: str
    category: Optional[str] = "other"


@router.get("/memories", response_model=list[Memory])
async def get_memories(user: dict = Depends(get_current_user), db=Depends(get_db)):
    result = db.table("user_memories").select(
        "id,content,category,source,created_at"
    ).eq("user_id", user["id"]).order("created_at", desc=True).execute()
    return result.data or []


@router.post("/memories", response_model=Memory)
async def create_memory(body: MemoryCreate, user: dict = Depends(get_current_user), db=Depends(get_db)):
    result = db.table("user_memories").insert({
        "user_id": user["id"],
        "content": body.content,
        "category": body.category,
        "source": "manual",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }).execute()
    if not result.data:
        raise HTTPException(status_code=500, detail="Failed to save memory")
    return result.data[0]


@router.delete("/memories/{memory_id}", status_code=204)
async def delete_memory(memory_id: str, user: dict = Depends(get_current_user), db=Depends(get_db)):
    result = db.table("user_memories").delete().eq("id", memory_id).eq("user_id", user["id"]).execute()
    if result.data is not None and len(result.data) == 0:
        raise HTTPException(status_code=404, detail="Memory not found")
