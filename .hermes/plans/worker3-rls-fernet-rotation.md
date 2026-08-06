# HIGH-Security Batch — Worker 3 Plan: RLS Deny-All (#8) + Fernet Key Rotation (#10)

> **For the executor (`agy`):** Implement task-by-task with verification. Restrict edits to `app/services/encryption.py`, `app/config.py`, `tests/test_encryption.py`, and NEW migration files under `migrations/`. Do NOT edit auth.py, assistant.py, guardrails.py, deps.py logic (other workers own those). Keep ruff + mypy clean.

**Goal:**
1. (#10) Replace single-key Fernet with `MultiFernet` supporting key rotation: encrypt with the primary key, decrypt with any configured key. Backwards compatible with existing ciphertext (current single key stays first/primary initially).
2. (#8) Add deny-all RLS (ENABLE + FORCE, no permissive policies) to all public tables that hold user data, so a leaked anon/publishable key cannot read rows — only the service-role key (which bypasses RLS) works, matching how the app connects.

**Repo:** `/home/ss/reviews/health-dashboard` (worktree). Tests: `pytest tests/ -v`. Lint `ruff check app/ tests/`, types `mypy app/ --ignore-missing-imports`.

**CI pytest env** (ci.yml): APP_ENCRYPTION_KEY is provided as a valid Fernet key via `secrets.APP_ENCRYPTION_KEY_TEST`; other vars are dummy strings. IMPORTANT: config changes must not break when only `APP_ENCRYPTION_KEY` is set (no rotation keys present).

---

## Context / current state

- `app/services/encryption.py`:
  ```python
  from cryptography.fernet import Fernet
  def _get_fernet() -> Fernet:
      settings = get_settings()
      return Fernet(settings.app_encryption_key.encode())
  def encrypt(plaintext: str) -> str: ...
  def decrypt(ciphertext: str) -> str: ...
  ```
- `app/config.py`: `Settings(BaseSettings)` with `app_encryption_key: str` (required). Pydantic-settings, `extra="ignore"`, env_file=".env". `get_settings()` is `@lru_cache`d and calls `Settings()  # type: ignore[call-arg]`.
- Encrypted at rest: OAuth `access_token_encrypted`, `refresh_token_encrypted` (see auth.py — do NOT edit auth.py; the encrypt/decrypt API must stay identical: `encrypt(str)->str`, `decrypt(str)->str`).
- `tests/test_encryption.py` exists — read it and keep it green (extend, don't break).
- Migrations are plain `.sql` applied to Supabase (coordinator applies via MCP; you only author files). Latest is `019_create_job_queue.sql`. Use next numbers `020`/`021` — COORDINATE: Worker 1 also adds `020_deletion_audit_log.sql`. **Worker 3 MUST use `021_enable_rls_deny_all.sql`** to avoid a number clash.

## Design — #10 MultiFernet rotation

- Add config field `app_encryption_keys: str = ""` (comma-separated additional/rotation keys, newest-first ordering convention). Keep `app_encryption_key` as the PRIMARY (required) key for backwards compat.
- `_get_multifernet()` builds `MultiFernet([Fernet(primary), Fernet(k1), Fernet(k2), ...])`. Order = primary first (used for encryption), then any keys from `app_encryption_keys`. MultiFernet encrypts with the first and decrypts by trying each in order.
- `encrypt()` uses the MultiFernet (encrypts with primary). `decrypt()` uses the MultiFernet (tries all keys) — so ciphertext encrypted under any listed key still decrypts. This enables rotation: add new key as primary, keep old key in `app_encryption_keys`, re-encrypt lazily.
- Optionally add `rotate(token: str) -> str` helper using `MultiFernet.rotate()` for future re-encryption jobs (nice-to-have; include it, it's cheap).
- Cache the MultiFernet with `@lru_cache` like settings, but ensure tests can reset it (use `get_settings.cache_clear()` pattern already in tests, and if you memoize the fernet, expose a way to clear or build from settings each call — simplest: build per call from cached settings; cheap enough. Prefer no module-level cache to avoid stale-key bugs in tests).

## Design — #8 RLS deny-all

- Identify all public user-data tables. Known set from migrations: `users`, `oauth_connections`, `app_sessions`, `samples`, `sessions`, `sync_runs`, `daily_metrics`, `raw_health_events`, `user_profiles`, `user_memories`, `assistant_runs`, `job_queue`. (Confirm by grepping `migrations/*.sql` for `CREATE TABLE`.)
- For each: `ALTER TABLE <t> ENABLE ROW LEVEL SECURITY;` and `ALTER TABLE <t> FORCE ROW LEVEL SECURITY;` with NO permissive policy → deny-all to every non-service-role connection. The app uses the service-role key (bypasses RLS), so functionality is unaffected.
- Use `IF EXISTS`-safe guards where possible (Postgres `ALTER TABLE` lacks IF EXISTS for ENABLE RLS pre-15; wrap in a `DO $$` block that checks `pg_tables` to stay idempotent and not fail on absent tables).

## Tasks

### Task 1: Confirm table inventory
Grep `migrations/*.sql` for `CREATE TABLE` (read the files) and produce the authoritative list of public tables holding user data. Record it in the migration comment.
**Verify:** list matches known set above (adjust if migrations reveal more/fewer).

### Task 2: Encryption tests first (TDD) — #10
**Files:** `tests/test_encryption.py` (extend)
- `test_encrypt_decrypt_roundtrip` (may already exist) still passes.
- `test_decrypt_with_rotated_key`: set primary = keyB, `app_encryption_keys = keyA`; encrypt a value under keyA (using a raw `Fernet(keyA)`), then assert `decrypt()` recovers it via MultiFernet.
- `test_encrypts_with_primary`: value encrypted by `encrypt()` decrypts with a raw `Fernet(primary)`.
- Use `get_settings.cache_clear()` + monkeypatch env / settings between cases (follow existing test style in the file).
Run `pytest tests/test_encryption.py -v` → EXPECT FAIL on new cases.

### Task 3: Implement MultiFernet — #10
**Files:** `app/config.py` (add `app_encryption_keys: str = ""`), `app/services/encryption.py` (MultiFernet build + rotate helper).
Make `pytest tests/test_encryption.py -v` pass. ruff + mypy clean. Ensure with ONLY `app_encryption_key` set (no rotation keys) everything still works (empty `app_encryption_keys` → single-key MultiFernet).

### Task 4: RLS migration — #8
**Files:** NEW `migrations/021_enable_rls_deny_all.sql`
Idempotent `DO $$ ... $$` block iterating the confirmed table list, ENABLE + FORCE RLS, guarded by existence check in `pg_tables`. Add a top comment explaining service-role bypass and that this is deny-all-by-default (no policies = no access for anon/authenticated keys).
**Verify:** valid SQL syntax (no execution — coordinator applies via Supabase MCP then runs `get_advisors(security)`).

### Task 5: Full suite + commit
`pytest tests/ -v` all green. ruff + mypy clean. Then:
```bash
git add -A && git commit -m "feat(security): MultiFernet key rotation (#10) + deny-all RLS on public tables (#8)"
```

## Risks / notes
- The encrypt/decrypt PUBLIC API MUST stay `encrypt(str)->str` / `decrypt(str)->str` — auth.py (owned by Worker 1) calls these unchanged.
- Migration numbering: **use 021** (Worker 1 uses 020). Do not reuse 020.
- Do NOT add permissive RLS policies — the whole point is deny-all + service-role bypass. Adding a policy would defeat #8.
- Keep mypy happy: `MultiFernet` is typed in `cryptography`; annotate return types.
- If existing `tests/test_encryption.py` monkeypatches `settings.app_encryption_key` directly, keep that path working.
