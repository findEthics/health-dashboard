"""Tests for the health-coach MCP server.

Covers the three things that actually matter for v1: identity comes from the
token (never a tool argument), the field allowlist holds, and timezone
resolution follows host -> profile -> UTC.
"""

from unittest.mock import MagicMock, patch

import pytest

from app.api.routers import mcp_coach

# ── token auth ────────────────────────────────────────────────────────────────


def test_hash_token_is_stable_and_not_reversible():
    h = mcp_coach.hash_token("hc_abc")
    assert h == mcp_coach.hash_token("hc_abc")
    assert "hc_abc" not in h
    assert len(h) == 64


def test_resolve_token_rejects_revoked():
    db = MagicMock()
    db.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value = MagicMock(
        data={"id": "t1", "user_id": "u1", "revoked_at": "2026-01-01T00:00:00Z"}
    )
    with patch.object(mcp_coach, "get_db", return_value=db):
        assert mcp_coach.resolve_token("hc_x") is None


def test_resolve_token_rejects_unknown():
    db = MagicMock()
    db.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value = MagicMock(
        data=None
    )
    with patch.object(mcp_coach, "get_db", return_value=db):
        assert mcp_coach.resolve_token("hc_nope") is None


def test_resolve_token_accepts_live_token():
    db = MagicMock()
    db.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value = MagicMock(
        data={"id": "t1", "user_id": "u1", "revoked_at": None}
    )
    with patch.object(mcp_coach, "get_db", return_value=db), patch(
        "app.services.ownership.is_owner", return_value=True):
        assert mcp_coach.resolve_token("hc_ok") == {"user_id": "u1", "token_id": "t1"}


# ── timezone resolution ───────────────────────────────────────────────────────


def test_timezone_prefers_host_value():
    with patch.object(mcp_coach, "_profile_timezone", return_value="Asia/Tokyo"):
        assert mcp_coach._resolve_timezone("u1", "Europe/Berlin") == ("Europe/Berlin", "host")


def test_timezone_falls_back_to_profile():
    with patch.object(mcp_coach, "_profile_timezone", return_value="Europe/Berlin"):
        assert mcp_coach._resolve_timezone("u1", None) == ("Europe/Berlin", "user_profile")


def test_timezone_falls_back_to_utc_when_profile_empty():
    with patch.object(mcp_coach, "_profile_timezone", return_value=None):
        assert mcp_coach._resolve_timezone("u1", None) == ("UTC", "fallback")


def test_timezone_rejects_garbage():
    with pytest.raises(ValueError, match="Unknown IANA timezone"):
        mcp_coach._resolve_timezone("u1", "Mars/Olympus")


# ── field allowlist ───────────────────────────────────────────────────────────


def test_scrub_removes_body_fat_at_any_depth():
    payload = {
        "windows": {
            "7d": {"steps": 9000, "body_fat_pct": 18.2, "body_fat_7d_avg": 18.4},
            "rows": [{"weight_latest": 70.1, "body_fat_pct": 18.0}],
        }
    }
    out = mcp_coach._scrub(payload)
    assert out["windows"]["7d"] == {"steps": 9000}
    assert out["windows"]["rows"] == [{"weight_latest": 70.1}]


def test_scrub_removes_location_and_raw_payloads():
    out = mcp_coach._scrub(
        {"latitude": 52.5, "longitude": 13.4, "raw_events": [1], "payload_json": {}, "steps": 1}
    )
    assert out == {"steps": 1}


@pytest.mark.asyncio
async def test_get_coach_context_rejects_bad_mode():
    token = mcp_coach._current_user.set({"user_id": "u1", "token_id": "t1"})
    try:
        with pytest.raises(ValueError, match="mode must be one of"):
            await mcp_coach.get_coach_context(mode="diagnose_me")
    finally:
        mcp_coach._current_user.reset(token)


@pytest.mark.asyncio
async def test_get_coach_context_requires_authenticated_user():
    with pytest.raises(ValueError, match="unauthenticated"):
        await mcp_coach.get_coach_context(mode="morning_brief")


@pytest.mark.asyncio
async def test_get_coach_context_strips_disallowed_top_level_keys():
    async def fake_build_context(user_id, mode, params, db, tz=None):
        return {
            "generated_at": "2026-08-30T07:00:00+02:00",
            "mode": mode,
            "windows": {"7d": {"steps": 8000}},
            "internal_debug": {"service_key": "leak"},
            "user_memories": ["private note"],
        }

    token = mcp_coach._current_user.set({"user_id": "u1", "token_id": "t1"})
    try:
        with patch.object(mcp_coach, "build_context", fake_build_context), patch.object(
            mcp_coach, "get_db", return_value=MagicMock()
        ), patch.object(mcp_coach, "_profile_timezone", return_value="Europe/Berlin"):
            out = await mcp_coach.get_coach_context(mode="morning_brief")
    finally:
        mcp_coach._current_user.reset(token)

    assert "internal_debug" not in out
    assert "user_memories" not in out
    assert out["timezone"] == "Europe/Berlin"
    assert out["timezone_source"] == "user_profile"
    assert out["windows"]["7d"]["steps"] == 8000


# ── transport host allow-list ─────────────────────────────────────────────────


def test_build_app_allows_deployed_host():
    """The MCP transport's DNS-rebinding guard defaults to localhost only, which
    421s every request in production. Regression test for that outage."""
    with patch.dict("os.environ", {"ALLOWED_HOSTS": "example.hf.space,localhost"}):
        mcp_coach.build_mcp_asgi_app()
    sec = mcp_coach.mcp_server.settings.transport_security
    assert "example.hf.space" in sec.allowed_hosts
    assert "https://example.hf.space" in sec.allowed_origins


def test_build_app_defaults_to_space_host_without_env():
    with patch.dict("os.environ", {}, clear=False):
        import os as _os

        _os.environ.pop("ALLOWED_HOSTS", None)
        mcp_coach.build_mcp_asgi_app()
    sec = mcp_coach.mcp_server.settings.transport_security
    assert "findethics-health-dashboard.hf.space" in sec.allowed_hosts
