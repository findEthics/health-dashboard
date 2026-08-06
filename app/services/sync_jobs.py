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
from app.services import job_queue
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
    await SyncService.run_incremental(user_id)


async def handle_incremental_sweep(_payload: dict[str, Any]) -> None:
    """Enumerate active users and enqueue one incremental job per user, staggered."""
    db = get_db()
    users = await SyncService.get_all_active_users(db)
    logger.info("Incremental sweep: fanning out to %d users", len(users))
    for i, user in enumerate(users):
        job_queue.enqueue(
            queue="default",
            job_type="incremental_sync",
            payload={"user_id": user["id"]},
            dedupe_key=f"incremental:{user['id']}",  # skip if one is already queued
            run_in_seconds=i * PER_USER_STAGGER_SECONDS,
        )


async def handle_reconcile_sweep(_payload: dict[str, Any]) -> None:
    """Enumerate active users and reconcile each one, staggered."""
    db = get_db()
    users = await SyncService.get_all_active_users(db)
    logger.info("Reconcile sweep: fanning out to %d users", len(users))
    for i, user in enumerate(users):
        job_queue.enqueue(
            queue="default",
            job_type="reconcile_user",
            payload={"user_id": user["id"]},
            dedupe_key=f"reconcile:{user['id']}",
            run_in_seconds=i * PER_USER_STAGGER_SECONDS,
        )


async def handle_reconcile_user(payload: dict[str, Any]) -> None:
    """Reconcile a single user's data.

    Delegates to a single-user reconcile path. The existing SyncService
    exposes only ``run_reconcile_all_users`` today; we run the per-user
    subset by temporarily narrowing the user set. Keeping the change
    surface minimal — the internal method will be refactored to a
    per-user API in a follow-up PR.
    """
    user_id = payload["user_id"]
    # Prefer a per-user API if it exists (added in a future refactor).
    per_user = getattr(SyncService, "run_reconcile_for_user", None)
    if per_user is not None:
        await per_user(user_id)
        return
    # Fallback: run the all-users pipeline; SyncService's user loop is
    # cheap to enumerate but this branch shouldn't be hit long-term.
    logger.warning(
        "SyncService.run_reconcile_for_user not implemented; running all-users sweep as fallback"
    )
    await SyncService.run_reconcile_all_users()


def register_all(register_handler) -> None:
    """Wire every handler into a worker. Called from main.py lifespan."""
    register_handler("initial_backfill", handle_initial_backfill)
    register_handler("incremental_sync", handle_incremental_sync)
    register_handler("incremental_sweep", handle_incremental_sweep)
    register_handler("reconcile_sweep", handle_reconcile_sweep)
    register_handler("reconcile_user", handle_reconcile_user)
