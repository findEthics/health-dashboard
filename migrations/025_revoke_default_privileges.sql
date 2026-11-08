-- 025: Stop future public-schema objects from automatically granting access
-- to the client-facing anon/authenticated roles. The app only uses the
-- service role server-side; every grant to clients must be explicit.
alter default privileges for role postgres in schema public revoke all on tables from anon, authenticated;
alter default privileges for role postgres in schema public revoke all on sequences from anon, authenticated;
alter default privileges for role postgres in schema public revoke all on functions from anon, authenticated;
alter default privileges for role postgres in schema public revoke execute on functions from public;
