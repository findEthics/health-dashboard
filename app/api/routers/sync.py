from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.api.deps import get_current_user, get_db, verify_sync_secret
from app.config import get_settings
from app.rate_limit import limiter
from app.services import job_queue

router = APIRouter(prefix="/api/sync", tags=["sync"])

# How long a job is allowed to run before another trigger is allowed to
# supersede it. Aligned with the worker's visibility timeout so a truly
# crashed job doesn't block the queue.
SYNC_TIMEOUT_MINUTES = 10


class SyncRunRequest(BaseModel):
    lookback_days: int | None = Field(default=None, ge=1, le=180)


@router.post("/run")
@limiter.limit("6/minute")
async def trigger_sync(
    request: Request,
    response: Response,
    body: SyncRunRequest | None = Body(default=None),
):
    """Trigger an incremental sync.

    - Session cookie → enqueue an incremental_sync job for that user.
    - X-Sync-Secret header → enqueue an incremental_sweep job (pg_cron path).

    Both paths return immediately; the worker picks the job up within
    ``JOB_QUEUE_POLL_INTERVAL`` seconds (default 2s). Dedupe keys prevent
    double-scheduling: if a job for this user is already pending/running,
    the second enqueue is a silent no-op and we return 202 anyway (the
    caller's intent — "make sure a sync happens" — is already satisfied).
    """
    queue_name = get_settings().job_queue_name
    sync_secret = request.headers.get("X-Sync-Secret")
    if sync_secret:
        await verify_sync_secret(request)
        job_queue.enqueue(
            queue=queue_name,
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

    conn = (
        db.table("oauth_connections")
        .select("id")
        .eq("user_id", user_id)
        .eq("provider", "google_health")
        .eq("status", "active")
        .maybe_single()
        .execute()
    )
    if not conn or not conn.data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active Google Health connection",
        )

    # Optimistic dedupe via the job queue's unique index. A stuck sync_run
    # row from a prior crash is no longer a blocker — the worker's
    # visibility timeout handles crash recovery independently.
    payload: dict[str, Any] = {"user_id": user_id}
    if body and body.lookback_days is not None:
        payload["lookback_days"] = body.lookback_days

    job_queue.enqueue(
        queue=queue_name,
        job_type="incremental_sync",
        payload=payload,
        dedupe_key=f"incremental:{user_id}",
        wake_existing=True,
    )
    return {"status": "queued", "message": "Incremental sync enqueued"}


@router.get("/status")
async def sync_status(user: dict = Depends(get_current_user)):
    """Get the latest sync run status and OAuth connection state for the user."""
    db = get_db()
    user_id = user["id"]

    result = (
        db.table("sync_runs")
        .select(
            "id, sync_type, status, started_at, completed_at, records_processed, error_message, window_start, window_end, details_json"
        )
        .eq("user_id", user_id)
        .order("started_at", desc=True)
        .limit(1)
        .maybe_single()
        .execute()
    )
    last_run = result.data if result and result.data else None

    if last_run and last_run.get("status") == "completed":
        last_successful_sync_at = last_run.get("completed_at")
    else:
        ok_res = (
            db.table("sync_runs")
            .select("completed_at")
            .eq("user_id", user_id)
            .eq("status", "completed")
            .order("completed_at", desc=True)
            .limit(1)
            .maybe_single()
            .execute()
        )
        last_successful_sync_at = (
            ok_res.data.get("completed_at") if ok_res and ok_res.data else None
        )

    conn_res = (
        db.table("oauth_connections")
        .select("status, updated_at, created_at")
        .eq("user_id", user_id)
        .eq("provider", "google_health")
        .maybe_single()
        .execute()
    )
    conn_data = conn_res.data if conn_res and conn_res.data else None
    connection_status = (conn_data.get("status") or "missing") if conn_data else "missing"

    token_age_days: int | None = None
    if connection_status == "active" and conn_data:
        connected_at_raw = conn_data.get("updated_at") or conn_data.get("created_at")
        if connected_at_raw:
            try:
                dt = datetime.fromisoformat(str(connected_at_raw).replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                token_age_days = max(0, (datetime.now(timezone.utc) - dt).days)
            except ValueError:
                token_age_days = None

    queue_name = get_settings().job_queue_name
    job_res = (
        db.table("job_queue")
        .select("status, attempts, run_at")
        .eq("queue", queue_name)
        .eq("dedupe_key", f"incremental:{user_id}")
        .in_("status", ["pending", "running"])
        .order("run_at", desc=False)
        .limit(1)
        .maybe_single()
        .execute()
    )
    pending_job = (
        {
            "status": job_res.data["status"],
            "attempts": job_res.data.get("attempts", 0),
            "run_at": job_res.data.get("run_at"),
        }
        if job_res and job_res.data
        else None
    )

    return {
        "status": last_run["status"] if last_run else "never_synced",
        "last_run": last_run,
        "connection_status": connection_status,
        "last_successful_sync_at": last_successful_sync_at,
        "pending_job": pending_job,
        "token_age_days": token_age_days,
    }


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

    result = (
        db.table("sync_runs")
        .select(
            "id, sync_type, status, started_at, completed_at, records_processed, error_message, window_start, window_end, details_json"
        )
        .eq("user_id", user_id)
        .order("started_at", desc=True)
        .limit(limit)
        .execute()
    )

    return {"runs": result.data or [], "count": len(result.data or [])}


@router.post("/reconcile")
async def trigger_reconcile(
    request: Request,
    _: bool = Depends(verify_sync_secret),
):
    """Nightly reconcile sweep — re-fetches the last 30 days for all active users.
    Called by pg_cron; requires X-Sync-Secret header."""
    job_queue.enqueue(
        queue=get_settings().job_queue_name,
        job_type="reconcile_sweep",
        dedupe_key="reconcile_sweep",
    )
    return {"status": "queued", "message": "Nightly reconcile sweep enqueued"}
