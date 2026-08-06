from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from datetime import datetime, timezone, timedelta
from app.api.deps import get_db, get_current_user, verify_sync_secret
from app.rate_limit import limiter
from app.services.sync_service import SyncService

router = APIRouter(prefix="/api/sync", tags=["sync"])

SYNC_TIMEOUT_MINUTES = 10


@router.post("/run")
@limiter.limit("6/minute")
async def trigger_sync(
    request: Request,
    background_tasks: BackgroundTasks,
):
    """Trigger an incremental sync.

    - Session cookie → incremental sync for that user only.
    - X-Sync-Secret header → incremental sweep for all active users (pg_cron path).
    """
    sync_secret = request.headers.get("X-Sync-Secret")
    if sync_secret:
        # Cron-triggered path — validate secret, run all users
        await verify_sync_secret(request)
        background_tasks.add_task(SyncService.run_incremental_all_users)
        return {"status": "started", "message": "Incremental sweep triggered for all users"}

    # Manual/user path — validate session
    try:
        user = await get_current_user(request)
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    db = get_db()
    user_id = user["id"]

    conn = db.table("oauth_connections").select("id").eq("user_id", user_id).eq("provider", "google_health").eq("status", "active").maybe_single().execute()
    if not conn or not conn.data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No active Google Health connection")

    # Check if a sync is already running. If it has been running longer than
    # SYNC_TIMEOUT_MINUTES it is assumed dead (server restarted mid-run) and
    # is marked failed so this run can proceed.
    running = db.table("sync_runs").select("id,started_at").eq("user_id", user_id).eq("status", "running").maybe_single().execute()
    if running and running.data:
        started_at = datetime.fromisoformat(running.data["started_at"].replace("Z", "+00:00"))
        age = datetime.now(timezone.utc) - started_at
        if age < timedelta(minutes=SYNC_TIMEOUT_MINUTES):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A sync is already in progress")
        # Stale lock — clear it and proceed
        now = datetime.now(timezone.utc).isoformat()
        db.table("sync_runs").update({
            "status": "failed",
            "completed_at": now,
            "error_message": "Marked failed - stuck running state, server likely restarted mid-run",
        }).eq("id", running.data["id"]).execute()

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


@router.post("/reconcile")
async def trigger_reconcile(
    background_tasks: BackgroundTasks,
    _: bool = Depends(verify_sync_secret),
):
    """Nightly reconcile sweep — re-fetches the last 30 days for all active users.
    Called by pg_cron; requires X-Sync-Secret header."""
    background_tasks.add_task(SyncService.run_reconcile_all_users)
    return {"status": "started", "message": "Nightly reconcile sweep triggered"}
