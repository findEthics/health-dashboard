import base64
import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from app.api.deps import get_current_user, get_db
from app.config import get_settings
from app.rate_limit import limiter
from app.schemas.auth import (
    AuthStatusResponse,
    DeleteAccountResponse,
    DeleteConfirmation,
    DeleteDataResponse,
)
from app.services.encryption import decrypt, encrypt

logger = logging.getLogger(__name__)


def _pkce_pair() -> tuple[str, str]:
    """Generate a PKCE code-verifier / code-challenge (S256) pair."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def _require_delete_confirmation(body: DeleteConfirmation) -> None:
    """Reject destructive ops unless the client echoes the literal 'DELETE'."""
    if body.confirm != "DELETE":
        raise HTTPException(status_code=400, detail="confirmation_required")


def _write_deletion_audit(db: Any, user_id: str, action: str, request: Request) -> None:
    """Best-effort audit record for a destructive operation (GDPR accountability)."""
    try:
        db.table("deletion_audit_log").insert(
            {
                "user_id": user_id,
                "action": action,
                "ip": request.client.host if request.client else None,
                "user_agent": request.headers.get("user-agent"),
            }
        ).execute()
    except Exception:
        logger.exception("Failed to write deletion audit record for user %s", user_id)


router = APIRouter(prefix="/api/auth", tags=["auth"])

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"

GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly",
    "https://www.googleapis.com/auth/googlehealth.health_metrics_and_measurements.readonly",
    "https://www.googleapis.com/auth/googlehealth.sleep.readonly",
    "openid",
    "email",
    "profile",
]


@router.get("/google/start")
@limiter.limit("30/minute")
async def google_oauth_start(request: Request):
    """Initiate Google OAuth flow."""
    settings = get_settings()
    state = secrets.token_urlsafe(32)
    verifier, challenge = _pkce_pair()
    auth_url = _build_auth_url(settings, state, code_challenge=challenge)

    response = RedirectResponse(url=auth_url)
    response.set_cookie(
        "oauth_state",
        state,
        httponly=True,
        samesite="lax",
        secure=settings.secure_cookies,
        max_age=600,
    )
    response.set_cookie(
        "oauth_code_verifier",
        verifier,
        httponly=True,
        samesite="lax",
        secure=settings.secure_cookies,
        max_age=600,
    )
    return response


def _build_auth_url(settings, state: str, *, code_challenge: str) -> str:
    """Build Google OAuth authorization URL."""
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": " ".join(GOOGLE_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    query = "&".join(f"{k}={v}" for k, v in params.items())
    return f"{GOOGLE_AUTH_URL}?{query}"


@router.get("/google/callback")
async def google_oauth_callback(
    request: Request,
    background_tasks: BackgroundTasks,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    """
    Handle Google OAuth callback.

    Exchanges authorization code for tokens, stores encrypted credentials,
    creates user session, and triggers initial data sync if first connection.
    """
    if error:
        return RedirectResponse(url="/connect?error=oauth_denied")

    if not code or not state:
        return RedirectResponse(url="/connect?error=missing_params")

    # Validate state
    stored_state = request.cookies.get("oauth_state")
    if not stored_state or stored_state != state:
        return RedirectResponse(url="/connect?error=state_mismatch")

    settings = get_settings()

    # PKCE: retrieve the per-flow verifier set at /start; without it the
    # exchange cannot complete against a challenge-bearing authorize request.
    code_verifier = request.cookies.get("oauth_code_verifier")

    # Exchange code for tokens
    try:
        async with httpx.AsyncClient() as client:
            token_data = {
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
            }
            if code_verifier:
                token_data["code_verifier"] = code_verifier
            token_resp = await client.post(GOOGLE_TOKEN_URL, data=token_data)
            if token_resp.status_code != 200:
                return RedirectResponse(url="/connect?error=token_exchange_failed")

            tokens = token_resp.json()

            # Get user info
            userinfo_resp = await client.get(
                GOOGLE_USERINFO_URL, headers={"Authorization": f"Bearer {tokens['access_token']}"}
            )
            if userinfo_resp.status_code != 200:
                return RedirectResponse(url="/connect?error=userinfo_failed")

            userinfo = userinfo_resp.json()
    except Exception:
        return RedirectResponse(url="/connect?error=request_failed")

    db = get_db()
    google_subject_id = userinfo["id"]

    from app.services.ownership import admits_google_identity

    if not admits_google_identity(db, userinfo):
        return RedirectResponse(url="/connect?error=owner_access_required")

    # Upsert user
    user_data = {
        "google_subject_id": google_subject_id,
        "display_name": userinfo.get("name"),
        "email": userinfo.get("email"),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    try:
        user_result = (
            db.table("users").update(user_data).eq("google_subject_id", google_subject_id).execute()
        )
        user = user_result.data[0]
        user_id = user["id"]
    except Exception:
        return RedirectResponse(url="/connect?error=user_creation_failed")

    # Check if this is a first connection
    try:
        existing_conn = (
            db.table("oauth_connections")
            .select("id,refresh_token_encrypted")
            .eq("user_id", user_id)
            .eq("provider", "google_health")
            .maybe_single()
            .execute()
        )
        is_first_connection = not existing_conn or existing_conn.data is None
    except Exception:
        return RedirectResponse(url="/connect?error=connection_lookup_failed")

    # Google can omit a refresh token on a subsequent authorization. Preserve
    # the existing encrypted token rather than replacing it with an empty one.
    stored_refresh = (
        encrypt(tokens["refresh_token"])
        if tokens.get("refresh_token")
        else (
            existing_conn.data.get("refresh_token_encrypted")
            if existing_conn and existing_conn.data
            else None
        )
    )
    if not stored_refresh:
        return RedirectResponse(url="/connect?error=refresh_token_required")

    # Encrypt and store tokens
    expires_at = None
    if tokens.get("expires_in"):
        expires_at = (
            datetime.now(timezone.utc) + timedelta(seconds=tokens["expires_in"])
        ).isoformat()

    conn_data = {
        "user_id": user_id,
        "provider": "google_health",
        "scopes_granted": GOOGLE_SCOPES,
        "access_token_encrypted": encrypt(tokens["access_token"]),
        "refresh_token_encrypted": stored_refresh,
        "access_token_expires_at": expires_at,
        "status": "active",
        "last_refresh_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    try:
        db.table("oauth_connections").upsert(conn_data, on_conflict="user_id,provider").execute()
    except Exception:
        return RedirectResponse(url="/connect?error=token_storage_failed")

    # Create session
    session_token = secrets.token_urlsafe(48)
    session_expires = datetime.now(timezone.utc) + timedelta(days=settings.session_expire_days)

    try:
        from app.api.deps import hash_session_token

        db.table("app_sessions").insert(
            {
                "user_id": user_id,
                # Store the sha256 hash so a DB read cannot be replayed as a live
                # cookie. Legacy `session_token` column is left NULL for new rows;
                # deps.get_current_user() still validates old plaintext rows during
                # rollout so existing users are not logged out.
                "session_token_hash": hash_session_token(session_token),
                "expires_at": session_expires.isoformat(),
            }
        ).execute()
    except Exception as exc:
        logger.exception("session_creation_failed", extra={"user_id": user_id})
        return RedirectResponse(
            url=f"/connect?error=session_creation_failed&reason={type(exc).__name__}"
        )

    # Trigger initial backfill if first connection
    if is_first_connection:
        try:
            from app.services import job_queue

            job_queue.enqueue(
                queue=settings.job_queue_name,
                job_type="initial_backfill",
                payload={"user_id": user_id, "access_token": tokens["access_token"]},
                dedupe_key=f"backfill:{user_id}",
                max_attempts=3,
            )
        except Exception:
            pass  # Sync will be retried later

    if not is_first_connection:
        try:
            from app.services import job_queue

            job_queue.enqueue(
                queue=settings.job_queue_name,
                job_type="incremental_sync",
                payload={"user_id": user_id},
                dedupe_key=f"incremental:{user_id}",
                wake_existing=True,
            )
        except Exception:
            logger.exception("Reconnect sync enqueue failed; scheduled sync will retry")

    base = settings.frontend_url or ""
    redirect_url = f"{base}/dashboard?sync=pending" if is_first_connection else f"{base}/dashboard"
    response = RedirectResponse(url=redirect_url)
    response.delete_cookie("oauth_state")
    response.delete_cookie("oauth_code_verifier")
    response.set_cookie(
        "health_session",
        session_token,
        httponly=True,
        samesite="strict",
        secure=settings.secure_cookies,
        max_age=settings.session_expire_days * 86400,
        path="/",
    )
    return response


@router.post("/disconnect")
async def disconnect(request: Request, user: dict = Depends(get_current_user)):
    """
    Disconnect Google Health account.

    Revokes refresh token and deletes session.
    """
    db = get_db()
    user_id = user["id"]

    # Get refresh token to revoke
    try:
        conn = (
            db.table("oauth_connections")
            .select("refresh_token_encrypted")
            .eq("user_id", user_id)
            .eq("provider", "google_health")
            .maybe_single()
            .execute()
        )

        if conn and conn.data:
            try:
                refresh_token = decrypt(conn.data["refresh_token_encrypted"])
                async with httpx.AsyncClient() as client:
                    await client.post(GOOGLE_REVOKE_URL, params={"token": refresh_token})
            except Exception:
                pass  # Best-effort revocation

            db.table("oauth_connections").update({"status": "revoked"}).eq(
                "user_id", user_id
            ).execute()
    except Exception:
        pass

    # Delete session
    session_token = request.cookies.get("health_session")
    if session_token:
        from app.api.deps import hash_session_token

        token_hash = hash_session_token(session_token)
        try:
            db.table("app_sessions").delete().or_(
                f"session_token_hash.eq.{token_hash},session_token.eq.{session_token}"
            ).execute()
        except Exception:
            pass

    response = Response(content='{"status": "disconnected"}', media_type="application/json")
    response.delete_cookie("health_session")
    return response


@router.delete("/data", response_model=DeleteDataResponse)
@limiter.limit("5/hour")
async def delete_health_data(
    request: Request,
    body: DeleteConfirmation,
    user: dict = Depends(get_current_user),
):
    """Delete all health data for the current user, preserving account and OAuth connection."""
    _require_delete_confirmation(body)
    db = get_db()
    user_id = user["id"]
    _write_deletion_audit(db, user_id, "delete_health_data", request)
    deleted = {}

    # Order respects FK: samples → sessions, then independent tables
    tables = [
        "assistant_runs",
        "samples",
        "sessions",
        "sync_runs",
        "daily_metrics",
        "raw_health_events",
    ]
    try:
        for table in tables:
            result = db.table(table).delete().eq("user_id", user_id).execute()
            deleted[table] = len(result.data) if result.data else 0
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Deletion failed: {str(e)}")

    return DeleteDataResponse(status="deleted", deleted=deleted)


@router.delete("/account", response_model=DeleteAccountResponse)
@limiter.limit("5/hour")
async def delete_account(
    request: Request,
    body: DeleteConfirmation,
    user: dict = Depends(get_current_user),
):
    """Delete the user account and all associated data, then clear session."""
    _require_delete_confirmation(body)
    db = get_db()
    user_id = user["id"]
    _write_deletion_audit(db, user_id, "delete_account", request)

    try:
        db.table("users").delete().eq("id", user_id).execute()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Account deletion failed: {str(e)}")

    # Best-effort session cleanup (user row cascade already dropped app_sessions)
    session_token = request.cookies.get("health_session")
    if session_token:
        from app.api.deps import hash_session_token

        token_hash = hash_session_token(session_token)
        try:
            db.table("app_sessions").delete().or_(
                f"session_token_hash.eq.{token_hash},session_token.eq.{session_token}"
            ).execute()
        except Exception:
            pass

    response = Response(content='{"status": "deleted"}', media_type="application/json")
    response.delete_cookie("health_session")
    return response


@router.get("/status", response_model=AuthStatusResponse)
async def auth_status(user: dict = Depends(get_current_user)):
    """Get current authentication and sync status."""
    db = get_db()
    user_id = user["id"]

    try:
        conn: Any = (
            db.table("oauth_connections")
            .select("scopes_granted, status")
            .eq("user_id", user_id)
            .eq("provider", "google_health")
            .maybe_single()
            .execute()
        )
    except Exception:
        conn = {"data": None}

    try:
        last_sync: Any = (
            db.table("sync_runs")
            .select("completed_at")
            .eq("user_id", user_id)
            .eq("status", "completed")
            .order("completed_at", desc=True)
            .limit(1)
            .maybe_single()
            .execute()
        )
    except Exception:
        last_sync = {"data": None}

    connected = conn is not None and conn.data is not None and conn.data.get("status") == "active"

    return AuthStatusResponse(
        connected=connected,
        user_id=user_id,
        display_name=user.get("display_name"),
        email=user.get("email"),
        scopes_granted=conn.data.get("scopes_granted", []) if (conn and conn.data) else [],
        last_sync_at=last_sync.data.get("completed_at") if (last_sync and last_sync.data) else None,
    )
