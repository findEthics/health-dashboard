-- Migration 023: canonical IANA timezone on user_profiles.
--
-- The MCP coach derives date windows from the calling host's timezone. When the
-- host does not supply one, we fall back to this profile value (and only then to
-- UTC, preserving the historical behaviour of assistant_context_builder).

ALTER TABLE user_profiles
  ADD COLUMN IF NOT EXISTS timezone TEXT;
