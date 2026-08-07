-- Migration 021: Enable deny-all RLS on all public user-data tables
--
-- Purpose: Ensures that no row can be read/written via the anon or
-- authenticated Supabase keys.  The application connects with the
-- service-role key which bypasses RLS entirely, so functionality is
-- unaffected.  This is a defence-in-depth measure: even if a
-- publishable/anon key leaks, the attacker cannot access any rows.
--
-- Strategy: ENABLE + FORCE Row Level Security on every table with NO
-- permissive policies.  Without a policy granting access, PostgreSQL
-- denies all operations for non-superuser / non-service-role roles.
--
-- Tables covered (confirmed via CREATE TABLE in migrations 001-019):
--   users, oauth_connections, sync_runs, raw_health_events,
--   daily_metrics, sessions, samples, assistant_runs, app_sessions,
--   user_profiles, user_memories, job_queue
--
-- Idempotent: wrapped in a DO block that checks pg_tables before
-- altering, so re-running is safe.

DO $$
DECLARE
    _tbl TEXT;
BEGIN
    FOR _tbl IN
        SELECT unnest(ARRAY[
            'users',
            'oauth_connections',
            'sync_runs',
            'raw_health_events',
            'daily_metrics',
            'sessions',
            'samples',
            'assistant_runs',
            'app_sessions',
            'user_profiles',
            'user_memories',
            'job_queue'
        ])
    LOOP
        -- Only act if the table actually exists in the public schema
        IF EXISTS (
            SELECT 1 FROM pg_tables
            WHERE schemaname = 'public' AND tablename = _tbl
        ) THEN
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', _tbl);
            EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY', _tbl);
        END IF;
    END LOOP;
END
$$;
