"""Health-coach MCP server (Streamable HTTP), mounted on the existing FastAPI app.

Design constraints (see ~/.hermes/plans/2026-08-30_portable-health-coach-mcp.md):

* Identity comes from the bearer token, resolved against `mcp_tokens`. The agent
  never passes a user id, and no user id is hardcoded in env.
* Read-only. No generic query tool, no raw events, no GPS, no ECG.
* Field allowlist: body fat and intraday samples are deliberately excluded from
  the agent path even though they exist in the database.
* Timezone is supplied by the calling host; falls back to the user's profile
  row, then UTC.
"""

from __future__ import annotations

import contextvars
import hashlib
import logging
import os
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, available_timezones

from mcp.server.fastmcp import FastMCP
from starlette.responses import JSONResponse
from starlette.types import Receive, Scope, Send

from app.api.deps import get_db
from app.services.assistant_context_builder import build_context

logger = logging.getLogger(__name__)

MODES = ("morning_brief", "nightly_brief", "weekly_coach", "chat_reply")

# Fields permitted to leave the server inside a tool response. Anything the
# context builder adds later is dropped unless it is added here on purpose.
_ALLOWED_TOP_LEVEL = {
    "generated_at",
    "mode",
    "timezone",
    "windows",
    "data_completeness",
    "user_profile",
}
_DENIED_SUBSTRINGS = ("body_fat", "latitude", "longitude", "ecg", "raw_", "payload")

# Populated per-request by the auth wrapper below.
_current_user: contextvars.ContextVar[dict] = contextvars.ContextVar("mcp_current_user")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def resolve_token(token: str) -> dict | None:
    """Return {'user_id':..., 'token_id':...} for a live token, else None."""
    db = get_db()
    try:
        res = (
            db.table("mcp_tokens")
            .select("id,user_id,revoked_at")
            .eq("token_hash", hash_token(token))
            .maybe_single()
            .execute()
        )
    except Exception:
        logger.warning("mcp token lookup failed")
        return None
    row = (res.data if res is not None else None) or None
    if not row or row.get("revoked_at"):
        return None
    from app.services.ownership import is_owner
    if not is_owner(db, row["user_id"]):
        return None
    return {"user_id": row["user_id"], "token_id": row["id"]}


def _touch(token_id: str) -> None:
    try:
        get_db().table("mcp_tokens").update(
            {"last_used_at": datetime.now(timezone.utc).isoformat()}
        ).eq("id", token_id).execute()
    except Exception:
        pass


def _profile_timezone(user_id: str) -> str | None:
    try:
        res = (
            get_db()
            .table("user_profiles")
            .select("timezone")
            .eq("user_id", user_id)
            .maybe_single()
            .execute()
        )
        data = (res.data if res is not None else None) or {}
        return data.get("timezone")
    except Exception:
        return None


def _resolve_timezone(user_id: str, requested: str | None) -> tuple[str, str]:
    """Return (iana_zone, source). Host value wins, then profile, then UTC."""
    if requested:
        if requested not in available_timezones():
            raise ValueError(
                f"Unknown IANA timezone {requested!r}. "
                "Pass a value like 'Europe/Berlin', or omit it to use the profile default."
            )
        return requested, "host"
    profile_tz = _profile_timezone(user_id)
    if profile_tz and profile_tz in available_timezones():
        return profile_tz, "user_profile"
    return "UTC", "fallback"


def _scrub(value: Any) -> Any:
    """Drop denied keys anywhere in the payload (defence in depth)."""
    if isinstance(value, dict):
        return {
            k: _scrub(v)
            for k, v in value.items()
            if not any(bad in k.lower() for bad in _DENIED_SUBSTRINGS)
        }
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    return value


mcp_server = FastMCP("health-coach")


@mcp_server.tool()
async def get_coach_context(mode: str, timezone: str | None = None) -> dict:
    """Return the user's health evidence for a coaching mode.

    Read-only. Returns aggregated metrics (steps, sleep, resting heart rate,
    weight trend, streaks, anomalies, goals) — never raw samples, location, or
    body-composition data.

    Args:
        mode: one of morning_brief, nightly_brief, weekly_coach, chat_reply.
        timezone: IANA zone of the calling host, e.g. "Europe/Berlin". Determines
            which calendar days the windows cover. Omit to use the user's profile
            timezone.
    """
    if mode not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)}")

    user = _current_user.get(None)
    if not user:
        raise ValueError("unauthenticated")

    tz, tz_source = _resolve_timezone(user["user_id"], timezone)

    ctx = await build_context(
        user_id=user["user_id"], mode=mode, params={"include_memories": False}, db=get_db(), tz=tz
    )
    ctx = {k: v for k, v in ctx.items() if k in _ALLOWED_TOP_LEVEL}
    ctx["timezone"] = tz
    ctx["timezone_source"] = tz_source
    return _scrub(ctx)


def _coverage_status(rows: list[dict], today: date) -> dict:
    """Seven calendar days ending today. Zero is present; null is missing."""
    start = today - timedelta(days=6)
    valid = []
    for row in rows:
        try:
            day = date.fromisoformat(row["metric_date"])
        except (KeyError, ValueError, TypeError):
            continue
        if day <= today:
            valid.append((day, row))
    latest = max((day for day, _ in valid), default=None)
    recent = [(day, row) for day, row in valid if day >= start]
    fields = {"steps": "steps_total", "sleep": "sleep_minutes_total",
              "resting_heart_rate": "resting_heart_rate_avg", "weight": "weight_latest"}
    coverage = {name: len({day for day, row in recent if row.get(field) is not None})
                for name, field in fields.items()}
    return {
        "latest_metric_date": latest.isoformat() if latest else None,
        "days_behind": (today - latest).days if latest else None,
        "days_with_data_last_7": len({day for day, row in recent
                                     if any(row.get(field) is not None for field in fields.values())}),
        "coverage_by_metric_last_7": coverage,
        "coverage_start": start.isoformat(), "coverage_end": today.isoformat(),
        "today_is_partial": True,
        "fresh_enough_for_current_coaching": latest is not None and (today-latest).days <= 1,
    }


@mcp_server.tool()
async def get_connection_status() -> dict:
    """Report whether health data is fresh enough to coach on.

    Returns the latest synced day, how many of the last 7 days have data, and the
    resolved timezone — so the agent can say "your data stops on X" instead of
    inventing numbers.
    """
    user = _current_user.get(None)
    if not user:
        raise ValueError("unauthenticated")

    tz, tz_source = _resolve_timezone(user["user_id"], None)
    today = datetime.now(ZoneInfo(tz)).date()

    db = get_db()
    res = (
        db.table("daily_metrics")
        .select("metric_date,steps_total,sleep_minutes_total,resting_heart_rate_avg,weight_latest")
        .eq("user_id", user["user_id"])
        .lte("metric_date", today.isoformat())
        .order("metric_date", desc=True)
        .limit(7)
        .execute()
    )
    status = _coverage_status(res.data or [], today)
    connections = db.table("oauth_connections").select("provider,status").eq(
        "user_id", user["user_id"]
    ).execute().data or []
    needs_reauth = any(c.get("status") == "error" for c in connections)
    status["fresh_enough_for_current_coaching"] &= bool(connections) and all(
        c.get("status") == "active" for c in connections)
    return {
        **status,
        "connections": connections,
        "reauthorization_may_be_required": needs_reauth,
        "timezone": tz,
        "timezone_source": tz_source,
        "checked_at": datetime.now(ZoneInfo(tz)).isoformat(),
    }


def _unauthorized() -> JSONResponse:
    return JSONResponse(
        {"error": "invalid_token"},
        status_code=401,
        headers={"WWW-Authenticate": 'Bearer realm="health-coach"'},
    )


class TokenAuthASGI:
    """Authenticate the bearer token, then hand off to the MCP transport."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        header = ""
        for k, v in scope.get("headers", []):
            if k == b"authorization":
                header = v.decode("latin-1")
                break

        if not header.lower().startswith("bearer "):
            await _unauthorized()(scope, receive, send)
            return

        token = header[7:].strip()
        if not token:
            await _unauthorized()(scope, receive, send)
            return

        user = resolve_token(token)
        if not user:
            await _unauthorized()(scope, receive, send)
            return

        _touch(user["token_id"])
        reset = _current_user.set(user)
        try:
            await self.app(scope, receive, send)
        finally:
            _current_user.reset(reset)


def build_mcp_asgi_app():
    """Streamable-HTTP MCP app, wrapped in bearer-token auth.

    The transport defaults to serving at ``/mcp`` inside its own app; since we
    mount it at ``/api/mcp`` we move it to the mount root so the endpoint is
    ``/api/mcp`` rather than ``/api/mcp/mcp``.

    The transport also runs its own DNS-rebinding guard whose default allow-list
    is localhost-only, which 421s every request once deployed. We widen it from
    the same ``ALLOWED_HOSTS`` env var the app's TrustedHostMiddleware uses, so
    there is one host allow-list to maintain rather than two.
    """
    mcp_server.settings.streamable_http_path = "/"

    hosts_env = os.getenv("ALLOWED_HOSTS", "").strip()
    extra = [h.strip() for h in hosts_env.split(",") if h.strip()] or [
        "findethics-health-dashboard.hf.space",
    ]
    sec = mcp_server.settings.transport_security
    if sec is None:
        from mcp.server.transport_security import TransportSecuritySettings

        sec = TransportSecuritySettings()
        mcp_server.settings.transport_security = sec
    for host in extra:
        sec.allowed_hosts.extend([host, f"{host}:*"])
        sec.allowed_origins.extend([f"https://{host}", f"https://{host}:*"])

    return TokenAuthASGI(mcp_server.streamable_http_app())
