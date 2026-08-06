
from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import get_current_user, get_db, verify_sync_secret
from app.rate_limit import limiter
from app.services import job_queue

router = APIRouter(prefix="/api/sync", tags=["sync"])

# How long a job is allowed to run before another trigger is allowed to
# supersede it. Aligned with the worker's visibility timeout so a truly
# crashed job doesn't block the queue.
SYNC_TIMEOUT_MINUTES = 10


@router.post("/run")
@limiter.limit("6/minute")
async def trigger_sync(request: Request):
    """Trigger an incremental sync.

    - Session cookie → enqueue an incremental_sync job for that user.
    - X-Sync-Secret header → enqueue an incremental_sweep job (pg_cron path).

    Both paths return immediately; the worker picks the job up within
    ``JOB_QUEUE_POLL_INTERVAL`` seconds (default 2s). Dedupe keys prevent
    double-scheduling: if a job for this user is already pending/running,
    the second enqueue is a silent no-op and we return 202 anyway (the
    caller's intent — "make sure a sync happens" — is already satisfied).
    """
    sync_secret = request.headers.get("X-Sync-Secret")
    if sync_secret:
        await verify_sync_secret(request)
        job_queue.enqueue(
            queue="default",
            job_type="incremental_sweep",
            dedupe_key="incremental_sweep",
        )
        return {"status": "queued", "message": "Incremental sweep enqueued for all users"}

    # Manual/user path — validate session
    try:
        user = await get_current_user(request)
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    db = get_db()
    user_id = user["id"]

    conn = db.table("oauth_connections").select("id").eq("user_id", user_id).eq(
        "provider", "google_health"
    ).eq("status", "active").maybe_single().execute()
    if not conn or not conn.data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active Google Health connection",
        )

    # Optimistic dedupe via the job queue's unique index. A stuck sync_run
    # row from a prior crash is no longer a blocker — the worker's
    # visibility timeout handles crash recovery independently.
    job_queue.enqueue(
        queue="default",
        job_type="incremental_sync",
        payload={"user_id": user_id},
        dedupe_key=f"incremental:{user_id}",
    )
    return {"status": "queued", "message": "Incremental sync enqueued"}


@router.get("/status")
async def sync_status(user: dict = Depends(get_current_user)):
    """Get the latest sync run status for the authenticated user."""
    db = get_db()
    user_id = user["id"]

    result = db.table("sync_runs").select(
        "id, sync_type, status, started_at, completed_at, records_processed, error_message, window_start, window_end, details_json"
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
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="limit must be between 1 and 100",
        )

    db = get_db()
    user_id = user["id"]

    result = db.table("sync_runs").select(
        "id, sync_type, status, started_at, completed_at, records_processed, error_message, window_start, window_end, details_json"
    ).eq("user_id", user_id).order("started_at", desc=True).limit(limit).execute()

    return {"runs": result.data or [], "count": len(result.data or [])}


@router.post("/reconcile")
async def trigger_reconcile(
    request: Request,
    _: bool = Depends(verify_sync_secret),
):
    """Nightly reconcile sweep — re-fetches the last 30 days for all active users.
    Called by pg_cron; requires X-Sync-Secret header."""
    job_queue.enqueue(
        queue="default",
        job_type="reconcile_sweep",
        dedupe_key="reconcile_sweep",
    )
    return {"status": "queued", "message": "Nightly reconcile sweep enqueued"}
