"""In-process async worker for the Postgres job queue.

Runs as an asyncio task alongside the FastAPI app (started in main.py's
lifespan). Handles the sync/reconcile/backfill jobs that used to run in
BackgroundTasks — but with crash recovery, retries, and per-user
backpressure via a sequential per-user job model.

Migrating to an out-of-process worker later is a one-line change: this
same code runs unchanged in a separate container, just without the
FastAPI mount.
"""

from __future__ import annotations

import asyncio
import logging
import os
import socket
import uuid
from typing import Awaitable, Callable, Optional

from app.config import get_settings
from app.services import job_queue

logger = logging.getLogger(__name__)

# Tunables (env-overridable; defaults sized for HF Space single-container).
POLL_INTERVAL_SECONDS = float(os.getenv("JOB_QUEUE_POLL_INTERVAL", "2.0"))
VISIBILITY_TIMEOUT_SECONDS = int(os.getenv("JOB_QUEUE_VISIBILITY", "600"))  # 10 min
HEARTBEAT_INTERVAL_SECONDS = int(os.getenv("JOB_QUEUE_HEARTBEAT", "60"))
DEFAULT_JOB_TIMEOUT_SECONDS = float(os.getenv("JOB_TIMEOUT_DEFAULT", "900"))
BACKFILL_JOB_TIMEOUT_SECONDS = float(os.getenv("JOB_TIMEOUT_BACKFILL", "3600"))
DEFAULT_QUEUE = "default"

# Registry of job_type -> async handler. Populated by ``register_handler``.
_handlers: dict[str, Callable[[dict], Awaitable[None]]] = {}


def register_handler(job_type: str, handler: Callable[[dict], Awaitable[None]]) -> None:
    """Register an async handler for a job_type."""
    _handlers[job_type] = handler
    logger.info("Registered job handler: %s", job_type)


def _worker_id() -> str:
    """Stable-per-process worker identity for lock ownership."""
    return f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:8]}"


async def _heartbeat_loop(job_id: str, worker_id: str, stop_event: asyncio.Event) -> None:
    """Push the job's visibility deadline forward while the handler runs."""
    try:
        while not stop_event.is_set():
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=HEARTBEAT_INTERVAL_SECONDS)
                return  # stop_event fired — handler done
            except asyncio.TimeoutError:
                pass
            try:
                ok = await asyncio.to_thread(
                    job_queue.heartbeat, job_id, worker_id, VISIBILITY_TIMEOUT_SECONDS
                )
                if not ok:
                    logger.warning("Heartbeat rejected for job %s — lock lost", job_id)
                    return
            except Exception:
                # Heartbeat is best-effort. A transient DB blip shouldn't kill
                # the handler — worst case the visibility timeout expires and
                # another worker retries.
                logger.warning("Heartbeat failed for job %s", job_id, exc_info=True)
    except asyncio.CancelledError:
        return


async def _run_one_job(job: dict) -> None:
    """Dispatch a claimed job to its handler with heartbeat + retry."""
    job_id = job["id"]
    job_type = job["job_type"]
    attempt = job["attempts"]
    worker = job.get("locked_by") or _worker_id()
    handler = _handlers.get(job_type)

    if handler is None:
        # Unknown job type — mark dead so it doesn't retry forever.
        logger.error("No handler for job_type=%s (id=%s)", job_type, job_id)
        await asyncio.to_thread(job_queue.fail, job_id, f"No handler registered for {job_type}", 60)
        return

    stop_event = asyncio.Event()
    hb_task = asyncio.create_task(_heartbeat_loop(job_id, worker, stop_event))
    timeout_seconds = (
        BACKFILL_JOB_TIMEOUT_SECONDS
        if job_type == "initial_backfill"
        else DEFAULT_JOB_TIMEOUT_SECONDS
    )

    try:
        logger.info("Running job %s type=%s attempt=%d", job_id, job_type, attempt)
        await asyncio.wait_for(
            handler(job.get("payload_json") or {}),
            timeout=timeout_seconds,
        )
        await asyncio.to_thread(job_queue.complete, job_id)
        logger.info("Job %s completed", job_id)
    except asyncio.TimeoutError:
        delay = job_queue.backoff_seconds(attempt)
        msg = f"Job {job_type} timed out after {timeout_seconds:.0f}s"
        logger.error("Job %s timed out (attempt %d), retrying in %ds", job_id, attempt, delay)
        try:
            await asyncio.to_thread(job_queue.fail, job_id, msg, delay)
        except Exception:
            logger.exception("Could not record timeout failure for job %s", job_id)
    except Exception as e:
        delay = job_queue.backoff_seconds(attempt)
        logger.exception("Job %s failed (attempt %d), retrying in %ds", job_id, attempt, delay)
        try:
            await asyncio.to_thread(job_queue.fail, job_id, str(e), delay)
        except Exception:
            logger.exception("Could not record failure for job %s", job_id)
    finally:
        stop_event.set()
        try:
            await hb_task
        except Exception:
            pass


async def run_forever(
    queue: Optional[str] = None, stop_event: Optional[asyncio.Event] = None
) -> None:
    """The main worker loop. Runs until stop_event fires (or forever)."""
    queue = queue or get_settings().job_queue_name or DEFAULT_QUEUE
    worker = _worker_id()
    logger.info("Job worker starting: worker_id=%s queue=%s", worker, queue)
    stop_event = stop_event or asyncio.Event()

    while not stop_event.is_set():
        try:
            job = await asyncio.to_thread(
                job_queue.claim_next, queue, worker, VISIBILITY_TIMEOUT_SECONDS
            )
        except Exception:
            logger.exception("claim_next failed; sleeping before retry")
            job = None

        if job is None:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=POLL_INTERVAL_SECONDS)
                return
            except asyncio.TimeoutError:
                continue

        await _run_one_job(job)

    logger.info("Job worker stopping: worker_id=%s", worker)
