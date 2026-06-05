from typing import Optional
from fastapi import Request, HTTPException, status
from supabase import create_client, Client
from app.config import get_settings


def get_db() -> Client:
    """Get Supabase client instance."""
    settings = get_settings()
    return create_client(settings.supabase_url, settings.supabase_service_role_key)


async def get_current_user(request: Request) -> dict:
    """
    Read health_session cookie, validate against app_sessions, return user dict.

    Args:
        request: FastAPI request object

    Returns:
        User dictionary from database

    Raises:
        HTTPException: If not authenticated or session expired
    """
    session_token = request.cookies.get("health_session")
    if not session_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )

    db = get_db()

    try:
        result = db.table("app_sessions").select(
            "*, users(*)"
        ).eq(
            "session_token", session_token
        ).gt(
            "expires_at", "now()"
        ).maybe_single().execute()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session validation failed"
        )

    if not result.data:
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

    return user


async def verify_sync_secret(request: Request) -> bool:
    """
    Validate X-Sync-Secret header for cron-triggered endpoints.

    Args:
        request: FastAPI request object

    Returns:
        True if secret is valid

    Raises:
        HTTPException: If secret is invalid or missing
    """
    settings = get_settings()
    secret = request.headers.get("X-Sync-Secret")
    if not secret or secret != settings.sync_webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid sync secret"
        )
    return True
