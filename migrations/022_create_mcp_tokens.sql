-- Migration 022: MCP client tokens for the health-coach MCP server.
--
-- Identity for the MCP server comes from the bearer token presented by the
-- agent host, never from a tool argument and never from a hardcoded env var.
-- We store only sha256(token); the raw token is shown once at issue time.
--
-- Revocation = UPDATE mcp_tokens SET revoked_at = now() WHERE id = ...

CREATE TABLE IF NOT EXISTS mcp_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    label TEXT NOT NULL DEFAULT 'unnamed-client',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_used_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_mcp_tokens_hash ON mcp_tokens(token_hash);
CREATE INDEX IF NOT EXISTS idx_mcp_tokens_user ON mcp_tokens(user_id);

-- Same deny-all posture as migration 021: the app connects with the
-- service-role key (bypasses RLS); anon/authenticated keys get nothing.
ALTER TABLE mcp_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE mcp_tokens FORCE ROW LEVEL SECURITY;
