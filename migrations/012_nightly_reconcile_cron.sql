-- Phase 5: Nightly reconcile sweep via pg_cron + pg_net
--
-- Prerequisites: pg_cron and pg_net extensions already enabled (see migration 011).
-- SYNC_WEBHOOK_SECRET must already be set:
--   ALTER DATABASE postgres SET app.sync_webhook_secret = '<your-secret>';
--   SELECT pg_reload_conf();
--
-- This job runs at 02:15 UTC every night and re-fetches the last 30 days for
-- every active user, catching any gaps or retroactive corrections from Google.

SELECT cron.schedule(
    'nightly-reconcile-30d',
    '15 2 * * *',
    $$
    SELECT net.http_post(
        url     := 'https://findethics-health-dashboard.hf.space/api/sync/reconcile',
        headers := jsonb_build_object(
            'Content-Type',  'application/json',
            'X-Sync-Secret', current_setting('app.sync_webhook_secret')
        ),
        body    := '{}'::jsonb
    );
    $$
);
