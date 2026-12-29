"""Job handlers for sync-related background work.

Register these with the worker on app startup. Each handler is a thin
wrapper that decodes a job payload and calls the existing SyncService
static methods, keeping the sync logic itself untouched.

Design note — per-user backpressure:
- ``incremental_sweep`` and ``reconcile_sweep`` don't do the work themselves.
  They enumerate active users and enqueue ONE ``incremental_sync`` /
  ``reconcile_user`` job per user, staggered by a small delay.
- The worker processes those per-user jobs serially, which means Google API
  calls fan out over minutes instead of hitting the rate limiter in one burst.
"""

from __future__ import annotations

import logging
from typing import Any

from app.api.deps import get_db
from app.config import get_settings
from app.services import job_queue
from app.services.exceptions import TokenRefreshError
from app.services.sync_service import SyncService

logger = logging.getLogger(__name__)

# Stagger per-user jobs enqueued from a sweep, to space out Google API calls.
PER_USER_STAGGER_SECONDS = 8


async def handle_initial_backfill(payload: dict[str, Any]) -> None:
    """Full historical backfill for a newly-connected user."""
    user_id = payload["user_id"]
    access_token = payload["access_token"]
    await SyncService.run_initial_backfill_task(user_id, access_token)


async def handle_incremental_sync(payload: dict[str, Any]) -> None:
    """Incremental sync for a single user."""
    user_id = payload["user_id"]
    lookback_days = payload.get("lookback_days")
    try:
        result = await SyncService.run_incremental(user_id, lookback_days=lookback_days)
    except TokenRefreshError as exc:
        logger.warning(
            "Permanent token failure for user %s; skipping queue retry: %s",
            user_id,
            exc.error_details,
        )
        return
    except ValueError as exc:
        msg = str(exc).lower()
        if "missing google health scopes" in msg or "no active oauth connection" in msg:
            logger.warning(
                "Permanent OAuth state for user %s; skipping queue retry: %s", user_id, exc
            )
            return
        raise

    if result.get("status") == "failed":
        raise RuntimeError(
            f"Incremental sync failed for all domains (run_id={result.get('run_id')})"
        )


async def handle_incremental_sweep(_payload: dict[str, Any]) -> None:
    """Enumerate syncable active users and enqueue one incremental job per user, staggered."""
    db = get_db()
    queue_name = get_settings().job_queue_name
    users = await SyncService.get_syncable_active_users(db)
    logger.info("Incremental sweep: fanning out to %d users", len(users))
    for i, user in enumerate(users):
        job_queue.enqueue(
            queue=queue_name,
            job_type="incremental_sync",
            payload={"user_id": user["id"]},
            dedupe_key=f"incremental:{user['id']}",  # skip if one is already queued
            run_in_seconds=i * PER_USER_STAGGER_SECONDS,
        )


async def handle_reconcile_sweep(_payload: dict[str, Any]) -> None:
    """Enumerate syncable active users and reconcile each one, staggered."""
    db = get_db()
    queue_name = get_settings().job_queue_name
    users = await SyncService.get_syncable_active_users(db)
    logger.info("Reconcile sweep: fanning out to %d users", len(users))
    for i, user in enumerate(users):
        job_queue.enqueue(
            queue=queue_name,
            job_type="reconcile_user",
            payload={"user_id": user["id"]},
            dedupe_key=f"reconcile:{user['id']}",
            run_in_seconds=i * PER_USER_STAGGER_SECONDS,
        )


async def handle_reconcile_user(payload: dict[str, Any]) -> None:
    """Reconcile a single user's data."""
    user_id = payload["user_id"]
    try:
        await SyncService.run_reconcile_for_user(user_id)
    except TokenRefreshError as exc:
        logger.warning(
            "Permanent token failure during reconcile for user %s; skipping queue retry: %s",
            user_id,
            exc.error_details,
        )
        return


def register_all(register_handler) -> None:
    """Wire every handler into a worker. Called from main.py lifespan."""
    register_handler("initial_backfill", handle_initial_backfill)
    register_handler("incremental_sync", handle_incremental_sync)
    register_handler("incremental_sweep", handle_incremental_sweep)
    register_handler("reconcile_sweep", handle_reconcile_sweep)
    register_handler("reconcile_user", handle_reconcile_user)
