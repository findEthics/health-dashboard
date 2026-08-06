-- Store only sha256(session_token) at rest so a DB compromise cannot be
-- replayed as active sessions. The raw token still lives in the user's cookie.
--
-- Rollout is backwards-compatible: existing rows keep their `session_token`
-- column populated and `app/api/deps.py::get_current_user` accepts either the
-- legacy plaintext token OR the new hash. New logins (post-deploy) write only
-- `session_token_hash`. After all legacy sessions expire (session_expire_days,
-- default 30), the `session_token` column can be dropped in a follow-up.

ALTER TABLE app_sessions
    ADD COLUMN IF NOT EXISTS session_token_hash TEXT;

-- Allow the legacy column to be NULL for new hashed-only rows.
ALTER TABLE app_sessions
    ALTER COLUMN session_token DROP NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS idx_app_sessions_token_hash
    ON app_sessions(session_token_hash)
    WHERE session_token_hash IS NOT NULL;

-- Follow-up migration (after >= session_expire_days days):
--   ALTER TABLE app_sessions DROP COLUMN session_token;
--   ALTER TABLE app_sessions ALTER COLUMN session_token_hash SET NOT NULL;
