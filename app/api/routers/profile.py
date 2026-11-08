from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_current_user, get_db
from app.schemas.profile import UserProfile, UserProfileUpdate

router = APIRouter(prefix="/api/user", tags=["profile"])


@router.get("/profile", response_model=UserProfile)
async def get_profile(user: dict = Depends(get_current_user), db=Depends(get_db)):
    result = db.table("user_profiles").select("*").eq("user_id", user["id"]).maybe_single().execute()
    if result is None or result.data is None:
        # Return empty default profile
        return UserProfile(user_id=user["id"])
    data = result.data
    return UserProfile(
        user_id=data["user_id"],
        weekly_schedule=data.get("weekly_schedule") or {},
        short_term_goals=data.get("short_term_goals") or [],
        long_term_goals=data.get("long_term_goals") or [],
        step_goal=data.get("step_goal"),
        sleep_goal_hours=data.get("sleep_goal_hours"),
        wake_time=data.get("wake_time"),
        bedtime=data.get("bedtime"),
    )


@router.post("/profile", response_model=UserProfile)
async def upsert_profile(body: UserProfileUpdate, user: dict = Depends(get_current_user), db=Depends(get_db)):
    update_data = body.model_dump(exclude_none=True)
    # Serialize nested models to dicts for Supabase
    if "weekly_schedule" in update_data:
        update_data["weekly_schedule"] = {k: v.model_dump() if hasattr(v, "model_dump") else v for k, v in update_data["weekly_schedule"].items()}
    if "short_term_goals" in update_data:
        update_data["short_term_goals"] = [g.model_dump() if hasattr(g, "model_dump") else g for g in update_data["short_term_goals"]]
    if "long_term_goals" in update_data:
        update_data["long_term_goals"] = [g.model_dump() if hasattr(g, "model_dump") else g for g in update_data["long_term_goals"]]

    update_data["user_id"] = user["id"]
    update_data["updated_at"] = datetime.now(timezone.utc).isoformat()

    result = db.table("user_profiles").upsert(update_data, on_conflict="user_id").execute()
    if not result.data:
        raise HTTPException(status_code=500, detail="Failed to save profile")

    return await get_profile(user=user, db=db)
