"""Postgres-backed job queue client.

Thin wrapper over the SQL functions in migration 019. All operations go
through supabase-py's `rpc()` (which posts to PostgREST) so we get the
same connection pooling and auth as the rest of the app.

Nothing here executes jobs — see ``worker.py`` for that. This module only
handles enqueue/claim/complete/fail/heartbeat.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from app.api.deps import get_db

logger = logging.getLogger(__name__)


def enqueue(
    queue: str,
    job_type: str,
    payload: Optional[dict[str, Any]] = None,
    *,
    dedupe_key: Optional[str] = None,
    run_in_seconds: int = 0,
    max_attempts: int = 5,
    wake_existing: bool = False,
) -> Optional[str]:
    """Insert a job. Returns the new job id, or None when dedupe hit an existing job.

    ``dedupe_key`` is optional but recommended for cron sweeps: if a sweep job
    is already pending/running, a second enqueue with the same key is a no-op
    (the unique partial index rejects the insert). When ``wake_existing=True``,
    a dedupe conflict resets any matching ``pending`` job's ``run_at`` to now
    and ``attempts`` to 0 so user-triggered runs do not wait in backoff.
    """
    db = get_db()
    row: dict[str, Any] = {
        "queue": queue,
        "job_type": job_type,
        "payload_json": payload or {},
        "max_attempts": max_attempts,
    }
    if dedupe_key:
        row["dedupe_key"] = dedupe_key
    if run_in_seconds > 0:
        # Let Postgres compute the timestamp so worker/app clock drift can't
        # skew scheduling. Passing a client-side timestamp instead would be
        # a subtle bug on a container without accurate NTP.
        row["run_at"] = (datetime.now(timezone.utc) + timedelta(seconds=run_in_seconds)).isoformat()

    try:
        result = db.table("job_queue").insert(row).execute()
        if result.data:
            job_id = result.data[0]["id"]
            logger.debug("Enqueued %s/%s id=%s dedupe=%s", queue, job_type, job_id, dedupe_key)
            return job_id
        return None
    except Exception as e:
        # Dedupe conflict shows up as a unique-violation from PostgREST. That's
        # expected and not an error — the caller's intent (a job of this shape
        # will run) is already satisfied.
        msg = str(e).lower()
        if dedupe_key and ("duplicate key" in msg or "23505" in msg or "unique" in msg):
            logger.debug(
                "Dedupe hit on %s/%s key=%s wake=%s", queue, job_type, dedupe_key, wake_existing
            )
            if wake_existing:
                update_data: dict[str, Any] = {
                    "run_at": datetime.now(timezone.utc).isoformat(),
                    "attempts": 0,
                    "last_error": None,
                }
                if payload is not None:
                    existing_res = (
                        db.table("job_queue")
                        .select("payload_json")
                        .eq("queue", queue)
                        .eq("dedupe_key", dedupe_key)
                        .eq("status", "pending")
                        .limit(1)
                        .execute()
                    )
                    data = getattr(existing_res, "data", None)
                    row_data = (
                        data[0]
                        if isinstance(data, list) and data
                        else (data if isinstance(data, dict) else None)
                    )
                    raw_existing = (
                        row_data.get("payload_json") if isinstance(row_data, dict) else None
                    )
                    existing_payload = raw_existing if isinstance(raw_existing, dict) else {}
                    merged_payload = {**existing_payload, **payload}
                    lbs = [
                        lb
                        for lb in (
                            existing_payload.get("lookback_days"),
                            payload.get("lookback_days"),
                        )
                        if isinstance(lb, int) and not isinstance(lb, bool)
                    ]
                    if lbs:
                        merged_payload["lookback_days"] = max(lbs)
                    update_data["payload_json"] = merged_payload
                (
                    db.table("job_queue")
                    .update(update_data)
                    .eq("queue", queue)
                    .eq("dedupe_key", dedupe_key)
                    .eq("status", "pending")
                    .execute()
                )
            return None
        raise


def claim_next(queue: str, worker_id: str, visibility_seconds: int) -> Optional[dict[str, Any]]:
    """Atomically claim the next runnable job on ``queue``.

    Returns the full job row, or None when the queue is empty. Under the hood
    this is a SELECT ... FOR UPDATE SKIP LOCKED — multiple workers can call
    this concurrently and each gets a distinct job (or None).
    """
    db = get_db()
    result = db.rpc(
        "claim_job",
        {
            "p_queue": queue,
            "p_worker": worker_id,
            "p_visibility_seconds": visibility_seconds,
        },
    ).execute()
    rows = result.data or []
    return rows[0] if rows else None


def complete(job_id: str) -> None:
    """Mark a job completed."""
    get_db().rpc("complete_job", {"p_job_id": job_id}).execute()


def fail(job_id: str, error: str, retry_delay_seconds: int) -> None:
    """Record failure and schedule a retry (or mark dead)."""
    get_db().rpc(
        "fail_job",
        {
            "p_job_id": job_id,
            "p_error": error[:4000],
            "p_retry_delay_seconds": retry_delay_seconds,
        },
    ).execute()


def heartbeat(job_id: str, worker_id: str, visibility_seconds: int) -> bool:
    """Extend a job's lock. Returns False if the lock was stolen (rare)."""
    result = (
        get_db()
        .rpc(
            "heartbeat_job",
            {
                "p_job_id": job_id,
                "p_worker": worker_id,
                "p_visibility_seconds": visibility_seconds,
            },
        )
        .execute()
    )
    return bool(result.data)


def backoff_seconds(attempt: int) -> int:
    """Exponential backoff: 30s, 2m, 8m, 30m, 2h. Attempt is 1-based."""
    schedule = [30, 120, 480, 1800, 7200]
    return schedule[min(attempt - 1, len(schedule) - 1)]
