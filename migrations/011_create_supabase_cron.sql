-- Run this AFTER enabling pg_cron extension in Supabase Dashboard → Extensions
-- Replace YOUR_HF_SPACE_URL and YOUR_SYNC_WEBHOOK_SECRET with real values

SELECT cron.schedule(
    'incremental-sync-every-3h',
    '0 */3 * * *',
    $$
    SELECT net.http_post(
        url := 'https://YOUR_HF_SPACE_URL/api/sync/run',
        headers := jsonb_build_object(
            'Content-Type', 'application/json',
            'X-Sync-Secret', 'YOUR_SYNC_WEBHOOK_SECRET'
        ),
        body := '{}'::jsonb
    );
    $$
);
