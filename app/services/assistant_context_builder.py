from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from supabase import Client

from app.services.data_queries import (
    get_last_sleep as shared_get_last_sleep,
)
from app.services.data_queries import (
    get_sleep_summary,
)
from app.services.embedding_service import generate_embedding
from app.services.guardrails import sanitize_untrusted_text


def _local_today(tz: str | None):
    """Return the caller's current local date.
    Date windows in this module are compared against `daily_metrics.metric_date`,
    which is a calendar date. Deriving those bounds from UTC shifts the window by
    the caller's UTC offset, so a brief requested early in the local morning can
    read the wrong row. When the caller supplies an IANA zone we use it; otherwise
    we preserve the historical UTC behaviour.
    """
    if tz:
        return datetime.now(ZoneInfo(tz)).date()
    return datetime.now(timezone.utc).date()


async def build_context(
    user_id: str, mode: str, params: dict, db: Client, tz: str | None = None
) -> dict:
    now = datetime.now(ZoneInfo(tz)) if tz else datetime.now(timezone.utc)
    context: dict[str, Any] = {
        "generated_at": now.isoformat(),
        "mode": mode,
        "timezone": tz or "UTC",
        "windows": {},
    }

    if mode in ("morning_brief", "chat_reply", "nightly_brief"):
        summary_7d = _get_summary(db, user_id, 7, tz)
        summary_30d = _get_summary(db, user_id, 30, tz)
        context["windows"]["7d"] = summary_7d
        context["windows"]["30d"] = summary_30d
        context["windows"]["last_night"] = _get_last_sleep(db, user_id)
        context["windows"]["today"] = _get_today(db, user_id, tz)
        context["data_completeness"] = {
            "days_with_data": summary_7d.get("days_with_data"),
            "days_requested": 7,
        }

    elif mode == "weekly_coach":
        summary_14d = _get_summary(db, user_id, 14, tz)
        context["windows"]["14d"] = summary_14d
        context["windows"]["streaks"] = _get_streaks(db, user_id, tz)
        context["windows"]["anomalies"] = _get_anomalies(db, user_id, tz)
        context["data_completeness"] = {
            "days_with_data": summary_14d.get("days_with_data"),
            "days_requested": 14,
        }

    elif mode == "chart_explainer":
        context["chart_data"] = params.get("chart_data")
        start = params.get("start", (now - timedelta(days=30)).date().isoformat())
        end = params.get("end", now.date().isoformat())
        context["windows"]["context_range"] = _get_range_summary(db, user_id, start, end)

    # Inject user profile (schedule + goals) if present
    context["user_profile"] = _get_user_profile(db, user_id)

    # Inject remembered facts from past chat sessions (semantic search when query available)
    if mode in ("morning_brief", "chat_reply", "nightly_brief"):
        _semantic_queries = {
            "morning_brief": "morning energy goals health habits",
            "nightly_brief": "sleep workout recovery daily summary",
            "chat_reply": params.get("user_message"),
        }
        context["user_memories"] = await _get_user_memories(
            db, user_id, query=_semantic_queries.get(mode)
        )

    return context


def _get_summary(db: Client, user_id: str, days: int, tz: str | None = None) -> dict:
    since = (_local_today(tz) - timedelta(days=days)).isoformat()
    result = db.table("daily_metrics").select(
        "metric_date,steps_total,sleep_minutes_total,sleep_7d_avg,resting_heart_rate_avg,weight_latest"
    ).eq("user_id", user_id).gte("metric_date", since).order("metric_date").execute()
    rows = result.data or []

    def _stats(vals):
        vals = [v for v in vals if v is not None]
        if not vals:
            return None
        avg = sum(vals) / len(vals)
        return {"avg": round(avg, 1), "min": min(vals), "max": max(vals), "count": len(vals)}

    steps = _stats([r.get("steps_total") for r in rows])
    hr = _stats([r.get("resting_heart_rate_avg") for r in rows])
    weights = [r.get("weight_latest") for r in rows if r.get("weight_latest")]

    days_with_data = len([r for r in rows if r.get("steps_total")])

    sleep_summary = get_sleep_summary(db, user_id, days)
    sleep_7d_avg_hours = round(sleep_summary["sleep_7d_avg_minutes"] / 60, 2) if sleep_summary["sleep_7d_avg_minutes"] else None
    sleep_nightly = _stats([float(r["sleep_minutes_total"]) / 60 for r in rows if r.get("sleep_minutes_total")])

    return {
        "days": days,
        "days_with_data": days_with_data,
        "steps": steps,
        "sleep_hours": {
            "rolling_avg": sleep_7d_avg_hours,
            "nightly_stats": sleep_nightly,
        },
        "resting_hr": hr,
        "weight": {"latest": weights[-1], "change": round(weights[-1] - weights[0], 2)} if len(weights) >= 2 else None,
    }


def _get_last_sleep(db: Client, user_id: str) -> dict | None:
    return shared_get_last_sleep(db, user_id)


def _get_today(db: Client, user_id: str, tz: str | None = None) -> dict:
    today = _local_today(tz).isoformat()
    result = db.table("daily_metrics").select(
        "steps_total,resting_heart_rate_avg,weight_latest"
    ).eq("user_id", user_id).eq("metric_date", today).maybe_single().execute()
    return (result.data if result is not None else None) or {}


def _get_streaks(db: Client, user_id: str, tz: str | None = None) -> dict:
    since = (_local_today(tz) - timedelta(days=14)).isoformat()
    result = db.table("daily_metrics").select(
        "metric_date,steps_total"
    ).eq("user_id", user_id).gte("metric_date", since).order("metric_date").execute()
    rows = result.data or []
    step_goal = 8000
    streak = 0
    for r in reversed(rows):
        if (r.get("steps_total") or 0) >= step_goal:
            streak += 1
        else:
            break
    return {"steps_goal_streak_days": streak, "goal": step_goal}


def _get_anomalies(db: Client, user_id: str, tz: str | None = None) -> list:
    since = (_local_today(tz) - timedelta(days=14)).isoformat()
    result = db.table("daily_metrics").select(
        "metric_date,steps_total,resting_heart_rate_avg,sleep_minutes_total"
    ).eq("user_id", user_id).gte("metric_date", since).order("metric_date").execute()
    rows = result.data or []

    anomalies = []
    steps_vals = [r["steps_total"] for r in rows if r.get("steps_total")]
    hr_vals = [r["resting_heart_rate_avg"] for r in rows if r.get("resting_heart_rate_avg")]

    if steps_vals:
        avg_steps = sum(steps_vals) / len(steps_vals)
        for r in rows:
            s = r.get("steps_total")
            if s and s < avg_steps * 0.5:
                anomalies.append({"date": r["metric_date"], "type": "low_steps", "value": s, "avg": round(avg_steps)})

    if hr_vals:
        avg_hr = sum(hr_vals) / len(hr_vals)
        for r in rows:
            hr = r.get("resting_heart_rate_avg")
            if hr and hr > avg_hr * 1.15:
                anomalies.append({"date": r["metric_date"], "type": "elevated_hr", "value": hr, "avg": round(avg_hr, 1)})

    return anomalies[:5]


def _get_range_summary(db: Client, user_id: str, start: str, end: str) -> dict:
    result = db.table("daily_metrics").select(
        "metric_date,steps_total,sleep_minutes_total,resting_heart_rate_avg,weight_latest"
    ).eq("user_id", user_id).gte("metric_date", start).lte("metric_date", end).order("metric_date").execute()
    rows = result.data or []

    def _stats(vals):
        vals = [v for v in vals if v is not None]
        if not vals:
            return None
        return {"avg": round(sum(vals) / len(vals), 1), "min": min(vals), "max": max(vals)}

    return {
        "range": {"start": start, "end": end},
        "steps": _stats([r.get("steps_total") for r in rows]),
        "sleep_hours": _stats([r.get("sleep_minutes_total", 0) / 60 for r in rows if r.get("sleep_minutes_total")]),
        "resting_hr": _stats([r.get("resting_heart_rate_avg") for r in rows]),
    }


async def _get_user_memories(db: Client, user_id: str, query: str | None = None) -> list:
    if query:
        try:
            embedding = await generate_embedding(query)
            if embedding:
                result: Any = db.rpc("search_user_memories", {
                    "p_user_id": user_id,
                    "p_embedding": embedding,
                    "p_limit": 10,
                }).execute()
                if result.data:
                    return _sanitize_memories(result.data)
        except Exception:
            pass
    # Recency fallback
    try:
        result = db.table("user_memories").select(
            "id,content,category,created_at"
        ).eq("user_id", user_id).order("created_at", desc=True).limit(20).execute()
        return _sanitize_memories(result.data or [])
    except Exception:
        return []


def _sanitize_memories(rows: list) -> list:
    """Defang injection attempts in user-authored memory content (#13)."""
    for row in rows:
        if isinstance(row, dict) and isinstance(row.get("content"), str):
            row["content"] = sanitize_untrusted_text(row["content"])
    return rows


# Free-text profile fields that are user-authored and therefore untrusted.
_UNTRUSTED_PROFILE_FIELDS = (
    "weekly_schedule",
    "short_term_goals",
    "long_term_goals",
)


def _get_user_profile(db: Client, user_id: str) -> dict:
    try:
        result = db.table("user_profiles").select(
            "weekly_schedule,short_term_goals,long_term_goals,sleep_goal_hours,wake_time,bedtime"
        ).eq("user_id", user_id).maybe_single().execute()
        if result is None or result.data is None:
            return {}
        data = result.data
        for field in _UNTRUSTED_PROFILE_FIELDS:
            if isinstance(data.get(field), str):
                data[field] = sanitize_untrusted_text(data[field])
        return data
    except Exception:
        return {}
