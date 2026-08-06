-- Audit trail for destructive account/data operations (GDPR accountability).
CREATE TABLE IF NOT EXISTS deletion_audit_log (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id      UUID,
    action       TEXT NOT NULL,
    requested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ip           TEXT,
    user_agent   TEXT
);
CREATE INDEX IF NOT EXISTS idx_deletion_audit_user ON deletion_audit_log(user_id);

-- Defense-in-depth: deny-all RLS (service-role bypasses; blocks any anon/authed key).
ALTER TABLE deletion_audit_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE deletion_audit_log FORCE ROW LEVEL SECURITY;
