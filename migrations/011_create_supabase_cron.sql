-- Phase 2: Scheduled incremental sync via pg_cron + pg_net
--
-- Prerequisites (one-time setup in Supabase Dashboard → Extensions):
--   1. Enable "pg_cron"  extension
--   2. Enable "pg_net"   extension
--
-- Then run this migration substituting the two placeholders:
--   YOUR_SYNC_WEBHOOK_SECRET  →  value of SYNC_WEBHOOK_SECRET from HF Space secrets
--
-- The HF Space URL is hard-coded below as the live production URL.

SELECT cron.schedule(
    'incremental-sync-every-3h',
    '0 */3 * * *',
    $$
    SELECT net.http_post(
        url     := 'https://findethics-health-dashboard.hf.space/api/sync/run',
        headers := jsonb_build_object(
            'Content-Type',  'application/json',
            'X-Sync-Secret', current_setting('app.sync_webhook_secret')
        ),
        body    := '{}'::jsonb
    );
    $$
);

-- Store the webhook secret as a Postgres config parameter so it never appears
-- in plain text in cron job definitions. Run once after enabling the extension:
--
--   ALTER DATABASE postgres SET app.sync_webhook_secret = '<your-secret>';
--
-- Then reload config:
--
--   SELECT pg_reload_conf();
