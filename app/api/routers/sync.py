from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
import httpx
from app.api.deps import get_db, get_current_user, verify_sync_secret
from app.services.sync_service import SyncService
from app.services.google_fitness_client import GoogleHealthClient, _to_rfc3339, _next_date

router = APIRouter(prefix="/api/sync", tags=["sync"])


@router.post("/run")
async def trigger_sync(
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
):
    """Trigger an incremental sync for the authenticated user."""
    db = get_db()
    user_id = user["id"]

    conn = db.table("oauth_connections").select("id").eq("user_id", user_id).eq("provider", "google_health").eq("status", "active").maybe_single().execute()
    if not conn or not conn.data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No active Google Health connection")

    # Check if a sync is already running
    running = db.table("sync_runs").select("id").eq("user_id", user_id).eq("status", "running").maybe_single().execute()
    if running and running.data:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A sync is already in progress")

    background_tasks.add_task(SyncService.run_incremental, user_id)
    return {"status": "started", "message": "Incremental sync triggered"}


@router.get("/status")
async def sync_status(user: dict = Depends(get_current_user)):
    """Get the latest sync run status for the authenticated user."""
    db = get_db()
    user_id = user["id"]

    result = db.table("sync_runs").select(
        "id, sync_type, status, started_at, completed_at, records_processed, error_message, window_start, window_end"
    ).eq("user_id", user_id).order("started_at", desc=True).limit(1).maybe_single().execute()

    if not result or not result.data:
        return {"status": "never_synced", "last_run": None}

    return {"status": result.data["status"], "last_run": result.data}


@router.get("/history")
async def sync_history(
    limit: int = 20,
    user: dict = Depends(get_current_user),
):
    """Get sync run history for the authenticated user."""
    if limit < 1 or limit > 100:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="limit must be between 1 and 100")

    db = get_db()
    user_id = user["id"]

    result = db.table("sync_runs").select(
        "id, sync_type, status, started_at, completed_at, records_processed, error_message, window_start, window_end"
    ).eq("user_id", user_id).order("started_at", desc=True).limit(limit).execute()

    return {"runs": result.data or [], "count": len(result.data or [])}


@router.get("/debug/steps-raw")
async def debug_steps_raw(user: dict = Depends(get_current_user)):
    """Debug: return raw Google Health API response for steps rollUp."""
    db = get_db()
    user_id = user["id"]
    conn = db.table("oauth_connections").select("access_token_encrypted, access_token_expires_at, refresh_token_encrypted").eq("user_id", user_id).eq("provider", "google_health").eq("status", "active").maybe_single().execute()
    if not conn or not conn.data:
        raise HTTPException(status_code=400, detail="No active Google Health connection")
    from app.services.encryption import decrypt
    from datetime import datetime, timezone
    expires_at = conn.data.get("access_token_expires_at")
    if expires_at and datetime.fromisoformat(expires_at) < datetime.now(timezone.utc):
        access_token = await GoogleHealthClient.refresh_access_token(conn.data["refresh_token_encrypted"])
    else:
        access_token = decrypt(conn.data["access_token_encrypted"])
    url = "https://health.googleapis.com/v4/users/me/dataTypes/steps/dataPoints:rollUp"
    body = {
        "range": {"startTime": _to_rfc3339("2026-06-01"), "endTime": _to_rfc3339(_next_date("2026-06-07"))},
        "windowSize": "86400s",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, json=body, headers={"Authorization": f"Bearer {access_token}"})
    return {"status": resp.status_code, "body": resp.json()}


@router.post("/reconcile")
async def trigger_reconcile(
    background_tasks: BackgroundTasks,
    _: bool = Depends(verify_sync_secret),
):
    """Nightly reconcile sweep — re-fetches the last 30 days for all active users.
    Called by pg_cron; requires X-Sync-Secret header."""
    background_tasks.add_task(SyncService.run_reconcile_all_users)
    return {"status": "started", "message": "Nightly reconcile sweep triggered"}
