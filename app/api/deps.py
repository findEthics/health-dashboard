from functools import lru_cache
from hashlib import sha256

from fastapi import HTTPException, Request, status
from supabase import Client, create_client

from app.config import get_settings


@lru_cache(maxsize=1)
def get_db() -> Client:
    """Build the Supabase client once and reuse it across requests.

    supabase-py's client is safe to share across requests (it wraps stateless
    HTTPX/GoTrue clients). Rebuilding it per request was creating a new TLS
    session and DNS lookup every hit — a real hot-path cost under load.
    """
    settings = get_settings()
    return create_client(settings.supabase_url, settings.supabase_service_role_key)


def hash_session_token(token: str) -> str:
    """Return the storage form of a session token.

    We keep only sha256(token) in the DB so a database read cannot be replayed
    as an active session cookie. The raw token lives only in the user's cookie.
    """
    return sha256(token.encode("utf-8")).hexdigest()


async def get_current_user(request: Request) -> dict:
    """
    Read health_session cookie, validate against app_sessions, return user dict.
    """
    session_token = request.cookies.get("health_session")
    if not session_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )

    db = get_db()
    token_hash = hash_session_token(session_token)

    try:
        # Try the hashed column first (new sessions post-migration 018).
        # Fall back to legacy plaintext column for any sessions issued before
        # rollout so users aren't logged out on deploy.
        result = db.table("app_sessions").select(
            "*, users(*)"
        ).or_(
            f"session_token_hash.eq.{token_hash},session_token.eq.{session_token}"
        ).gt(
            "expires_at", "now()"
        ).maybe_single().execute()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session validation failed"
        )

    if not result or not result.data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid"
        )

    user = result.data.get("users")
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )

    from app.services.ownership import is_owner
    if not is_owner(db, user["id"]):
        raise HTTPException(status_code=401, detail="Owner access required")
    return user


async def verify_sync_secret(request: Request) -> bool:
    """Validate X-Sync-Secret header for cron-triggered endpoints."""
    settings = get_settings()
    secret = request.headers.get("X-Sync-Secret")
    if not secret or secret != settings.sync_webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid sync secret"
        )
    return True
