# HIGH-Security Batch — Worker 1 Plan: OAuth PKCE (#9) + Destructive-Op Hardening (#12)

> **For the executor (`agy`):** Implement task-by-task. After each task run the verification. Do NOT touch any files outside `app/api/routers/auth.py`, `app/config.py`, `tests/test_auth.py`, and a new `migrations/020_deletion_audit_log.sql`. TDD where practical. Keep ruff + mypy clean.

**Goal:** Add PKCE (S256) to the Google OAuth flow and harden the account/data deletion endpoints with a re-auth confirmation challenge + an audit-log record.

**Repo:** `/home/ss/reviews/health-dashboard` (worktree). Backend = FastAPI. Tests via `pytest tests/ -v`. Lint `ruff check app/ tests/`, types `mypy app/ --ignore-missing-imports`.

**CI env vars for pytest** (already in `.github/workflows/ci.yml`): GOOGLE_CLIENT_ID=test, GOOGLE_CLIENT_SECRET=test, GOOGLE_REDIRECT_URI=http://localhost:8000/api/auth/google/callback, SUPABASE_URL=https://test.supabase.co, SUPABASE_SERVICE_ROLE_KEY=test, APP_ENCRYPTION_KEY=<valid fernet>, SYNC_WEBHOOK_SECRET=test-secret, HF_API_TOKEN=test, SESSION_SECRET_KEY=test-session-key-32chars-minimum!!

---

## Context / current state

- `app/api/routers/auth.py`:
  - `google_oauth_start` (L35): builds `state`, sets `oauth_state` cookie (httponly, samesite=lax, secure, max_age=600), redirects to `_build_auth_url`.
  - `_build_auth_url` (L55): dict → `&`.join. Manually concatenates params WITHOUT urlencoding (fine for our values but note it).
  - `google_oauth_callback` (L70): validates `state` vs `oauth_state` cookie, POSTs to `GOOGLE_TOKEN_URL` with code/client_id/client_secret/redirect_uri/grant_type.
  - `delete_health_data` (L293, DELETE `/api/auth/data`, `@limiter.limit("5/hour")`): loops tables deleting by user_id.
  - `delete_account` (L320, DELETE `/api/auth/account`, `@limiter.limit("5/hour")`): deletes users row.
- Cookies use `secure=settings.secure_cookies`, `httponly=True`.

## PKCE design

- Generate `code_verifier = secrets.token_urlsafe(64)` (43-128 chars).
- `code_challenge = base64url(sha256(code_verifier))` no padding, method S256.
- In `google_oauth_start`: set cookie `oauth_code_verifier` (httponly, samesite=lax, secure=settings.secure_cookies, max_age=600). Add `code_challenge` + `code_challenge_method=S256` to auth URL params.
- In `google_oauth_callback`: read `oauth_code_verifier` cookie; if missing → `RedirectResponse("/connect?error=pkce_missing")`. Add `code_verifier` to the token-exchange POST body. Delete the `oauth_code_verifier` cookie on the final response (both success and by clearing alongside `oauth_state`).

## Deletion hardening design

- **Re-auth challenge:** require an explicit confirmation token in the request body. Add a Pydantic body model to `app/schemas/auth.py` reuse or inline: `class DeleteConfirmation(BaseModel): confirm: str`. Require `confirm == "DELETE"` (case-sensitive) else raise `HTTPException(400, "confirmation_required")`. Apply to BOTH `delete_health_data` and `delete_account`. (This is the pragmatic re-auth surrogate for a cookie-only app — no password exists; it forces an explicit typed intent and blocks CSRF-style drive-by deletes since it needs a JSON body a form-post can't trivially forge cross-site with SameSite=strict session cookie.)
- **Audit log:** new table `deletion_audit_log` (migration 020). Insert a row on every delete attempt (before performing deletion): columns `id uuid default gen_random_uuid()`, `user_id uuid`, `action text` ('delete_data'|'delete_account'), `requested_at timestamptz default now()`, `ip text`, `user_agent text`. Read IP from `request.client.host` and UA from `request.headers.get("user-agent")`. Insert best-effort (wrap in try/except, never block the deletion on audit failure, but DO log).

---

## Task 1: Migration 020 — deletion_audit_log

**Files:** Create `migrations/020_deletion_audit_log.sql`

```sql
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
```

**Verify:** file exists, valid SQL (no execution here — coordinator applies via Supabase MCP).

## Task 2: PKCE helpers + start endpoint

**Files:** Modify `app/api/routers/auth.py`

Add near top (after imports):
```python
import base64
import hashlib

def _pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge
```

Update `google_oauth_start` to generate the pair, add `code_challenge`/`code_challenge_method=S256` into `_build_auth_url` (extend its params dict), and set the `oauth_code_verifier` cookie. Update `_build_auth_url` signature to accept `code_challenge: str`.

**Verify:** `python -c "import app.api.routers.auth"`; ruff + mypy clean.

## Task 3: PKCE callback exchange

**Files:** Modify `app/api/routers/auth.py`

In `google_oauth_callback`: read `oauth_code_verifier` cookie (redirect to `/connect?error=pkce_missing` if absent), add `"code_verifier": code_verifier` to the token POST `data`, and delete the `oauth_code_verifier` cookie on the final redirect response (next to `response.delete_cookie("oauth_state")`).

**Verify:** ruff + mypy clean.

## Task 4: Deletion confirmation + audit — tests first (TDD)

**Files:** Modify `tests/test_auth.py`

Add tests:
- `test_delete_data_requires_confirmation`: DELETE `/api/auth/data` with body `{"confirm":"nope"}` → 400.
- `test_delete_data_with_confirmation_succeeds`: body `{"confirm":"DELETE"}` → 200 and writes an audit row (assert the mocked db saw a `deletion_audit_log` insert).
- Mirror both for `/api/auth/account`.

Follow the existing mocking style already in `tests/test_auth.py` (inspect how `get_db`/`get_current_user` are patched and how the fake supabase table chain is asserted). Run: `pytest tests/test_auth.py -v` → EXPECT FAIL.

## Task 5: Implement confirmation + audit

**Files:** Modify `app/api/routers/auth.py` (+ `app/schemas/auth.py` if adding the model there)

- Add `DeleteConfirmation` body model.
- Add `confirm: DeleteConfirmation` param (via `body: DeleteConfirmation`) to both delete endpoints; reject when `body.confirm != "DELETE"` with `HTTPException(400, detail="confirmation_required")`.
- Add a helper `_write_deletion_audit(db, user_id, action, request)` that inserts into `deletion_audit_log` (best-effort try/except with `logger.exception` on failure). Call it at the start of each delete handler.

**Verify:** `pytest tests/test_auth.py -v` → all pass. `ruff check app/ tests/` clean. `mypy app/ --ignore-missing-imports` clean.

## Task 6: Full suite + commit

Run `pytest tests/ -v` (whole suite must stay green — the OAuth-start test may need updating for the new cookie/params; update it, do not weaken assertions). Then:
```bash
git add -A && git commit -m "feat(security): OAuth PKCE (#9) + deletion re-auth confirmation & audit log (#12)"
```

## Risks / notes
- Existing OAuth-start test likely asserts the redirect URL / cookies — update it to expect the new `code_challenge` param and `oauth_code_verifier` cookie.
- Do NOT change `secure_cookies` defaults or samesite on the session cookie.
- Manual OAuth E2E against real Google is out of scope (bot detection) — unit tests only.
