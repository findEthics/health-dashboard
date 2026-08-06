-- Postgres-backed job queue for background work (sync, reconcile, backfill).
--
-- Replaces FastAPI BackgroundTasks so long-running jobs survive server
-- restarts, can retry on transient errors, and can be observed/administered
-- from SQL. Uses SELECT ... FOR UPDATE SKIP LOCKED — the standard modern
-- pattern (pg_boss, graphile-worker, river, Rails Solid Queue all use it).
--
-- Design:
--   * Multiple in-process workers can safely claim in parallel — SKIP LOCKED
--     ensures each job is picked up by exactly one worker.
--   * `visibility_timeout_seconds`: if a worker dies mid-job, the job becomes
--     re-claimable after this window (heartbeat pushes it forward for live
--     workers). No blanket "mark all running as failed on startup" needed.
--   * `max_attempts` + `attempts` + exponential backoff via run_at.
--   * Jobs are keyed by (queue, dedupe_key) — enqueue is idempotent when the
--     caller passes a dedupe_key (used for cron sweeps to avoid double-fires
--     if pg_cron and a manual trigger overlap).

CREATE TABLE IF NOT EXISTS job_queue (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    queue           TEXT NOT NULL,
    job_type        TEXT NOT NULL,
    payload_json    JSONB NOT NULL DEFAULT '{}'::jsonb,
    dedupe_key      TEXT,
    run_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    locked_at       TIMESTAMPTZ,
    locked_by       TEXT,
    lock_expires_at TIMESTAMPTZ,
    attempts        INT NOT NULL DEFAULT 0,
    max_attempts    INT NOT NULL DEFAULT 5,
    last_error      TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at    TIMESTAMPTZ,
    status          TEXT NOT NULL DEFAULT 'pending'   -- pending | running | completed | failed | dead
);

-- Fast claim: workers scan pending jobs whose run_at has arrived, ordered by
-- run_at. Partial index keeps it tiny even when the completed archive grows.
CREATE INDEX IF NOT EXISTS idx_job_queue_claim
    ON job_queue (queue, run_at)
    WHERE status IN ('pending', 'running');

-- Enforce enqueue idempotency when dedupe_key is set. A retry of the same
-- logical job while an earlier attempt is still pending/running is a no-op.
CREATE UNIQUE INDEX IF NOT EXISTS idx_job_queue_dedupe
    ON job_queue (queue, dedupe_key)
    WHERE dedupe_key IS NOT NULL AND status IN ('pending', 'running');

-- Housekeeping: index for reaping completed rows past retention window.
CREATE INDEX IF NOT EXISTS idx_job_queue_completed
    ON job_queue (completed_at)
    WHERE status IN ('completed', 'failed', 'dead');


-- ============================================================================
-- claim_job: atomic FOR UPDATE SKIP LOCKED pull-one.
--   Called by workers with (queue_name, worker_id, visibility_seconds).
--   Returns 0 or 1 rows. Sets status='running', locked_at=now,
--   lock_expires_at=now+visibility, increments attempts.
--   Also re-claims any 'running' job whose lock has expired (crash recovery).
-- ============================================================================
CREATE OR REPLACE FUNCTION claim_job(
    p_queue TEXT,
    p_worker TEXT,
    p_visibility_seconds INT
) RETURNS SETOF job_queue
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    UPDATE job_queue
    SET status          = 'running',
        locked_at       = NOW(),
        locked_by       = p_worker,
        lock_expires_at = NOW() + (p_visibility_seconds || ' seconds')::INTERVAL,
        attempts        = attempts + 1
    WHERE id = (
        SELECT id FROM job_queue
        WHERE queue = p_queue
          AND (
              (status = 'pending' AND run_at <= NOW())
              OR (status = 'running' AND lock_expires_at < NOW())  -- crash recovery
          )
        ORDER BY run_at
        FOR UPDATE SKIP LOCKED
        LIMIT 1
    )
    RETURNING *;
END;
$$;


-- ============================================================================
-- complete_job: mark done. Called by worker after successful handler.
-- ============================================================================
CREATE OR REPLACE FUNCTION complete_job(p_job_id UUID)
RETURNS VOID
LANGUAGE SQL
AS $$
    UPDATE job_queue
    SET status = 'completed',
        completed_at = NOW(),
        locked_at = NULL,
        locked_by = NULL,
        lock_expires_at = NULL,
        last_error = NULL
    WHERE id = p_job_id;
$$;


-- ============================================================================
-- fail_job: record error, schedule retry (or mark dead if attempts exhausted).
--   p_retry_delay_seconds: how far in the future to retry.
-- ============================================================================
CREATE OR REPLACE FUNCTION fail_job(
    p_job_id UUID,
    p_error TEXT,
    p_retry_delay_seconds INT
) RETURNS VOID
LANGUAGE plpgsql
AS $$
DECLARE
    v_attempts INT;
    v_max_attempts INT;
BEGIN
    SELECT attempts, max_attempts INTO v_attempts, v_max_attempts
    FROM job_queue WHERE id = p_job_id;

    IF v_attempts >= v_max_attempts THEN
        UPDATE job_queue
        SET status = 'dead',
            completed_at = NOW(),
            locked_at = NULL,
            locked_by = NULL,
            lock_expires_at = NULL,
            last_error = LEFT(p_error, 4000)
        WHERE id = p_job_id;
    ELSE
        UPDATE job_queue
        SET status = 'pending',
            run_at = NOW() + (p_retry_delay_seconds || ' seconds')::INTERVAL,
            locked_at = NULL,
            locked_by = NULL,
            lock_expires_at = NULL,
            last_error = LEFT(p_error, 4000)
        WHERE id = p_job_id;
    END IF;
END;
$$;


-- ============================================================================
-- heartbeat_job: worker pushes its lock forward so a slow-but-alive handler
-- isn't preempted by another worker. Call every N seconds where N < visibility.
-- ============================================================================
CREATE OR REPLACE FUNCTION heartbeat_job(
    p_job_id UUID,
    p_worker TEXT,
    p_visibility_seconds INT
) RETURNS BOOLEAN
LANGUAGE plpgsql
AS $$
DECLARE v_ok BOOLEAN;
BEGIN
    UPDATE job_queue
    SET lock_expires_at = NOW() + (p_visibility_seconds || ' seconds')::INTERVAL
    WHERE id = p_job_id
      AND locked_by = p_worker
      AND status = 'running'
    RETURNING TRUE INTO v_ok;
    RETURN COALESCE(v_ok, FALSE);
END;
$$;


-- ============================================================================
-- reap_completed_jobs: housekeeping. Delete rows older than retention_days.
-- Call from pg_cron once a day.
-- ============================================================================
CREATE OR REPLACE FUNCTION reap_completed_jobs(p_retention_days INT DEFAULT 14)
RETURNS INT
LANGUAGE plpgsql
AS $$
DECLARE v_count INT;
BEGIN
    WITH d AS (
        DELETE FROM job_queue
        WHERE status IN ('completed', 'failed')
          AND completed_at < NOW() - (p_retention_days || ' days')::INTERVAL
        RETURNING 1
    )
    SELECT COUNT(*) INTO v_count FROM d;
    RETURN v_count;
END;
$$;


-- Security: job_queue lives in the `public` schema, so PostgREST would expose
-- it to anon/authenticated roles unless RLS blocks them. Enable RLS with NO
-- policies (deny-all) — the app's service-role client bypasses RLS, end users
-- get zero access. search_path is pinned on every function to prevent
-- search_path hijacking (Supabase linter 0011).
ALTER TABLE job_queue ENABLE ROW LEVEL SECURITY;
ALTER TABLE job_queue FORCE ROW LEVEL SECURITY;

ALTER FUNCTION claim_job(TEXT, TEXT, INT) SET search_path = public, pg_temp;
ALTER FUNCTION complete_job(UUID) SET search_path = public, pg_temp;
ALTER FUNCTION fail_job(UUID, TEXT, INT) SET search_path = public, pg_temp;
ALTER FUNCTION heartbeat_job(UUID, TEXT, INT) SET search_path = public, pg_temp;
ALTER FUNCTION reap_completed_jobs(INT) SET search_path = public, pg_temp;
