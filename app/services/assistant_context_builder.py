from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from supabase import Client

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
    profile = _get_user_profile(db, user_id)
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
        context["windows"]["last_night"] = _get_last_sleep(db, user_id, tz)
        context["windows"]["today"] = _get_today(db, user_id, tz)
        context["data_completeness"] = {
            "days_with_data": summary_7d.get("days_with_data"),
            "days_requested": 7,
        }

    elif mode == "weekly_coach":
        summary_14d = _get_summary(db, user_id, 14, tz)
        context["windows"]["14d"] = summary_14d
        context["windows"]["streaks"] = _get_streaks(db, user_id, tz, profile.get("step_goal"))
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
    context["user_profile"] = profile

    # Inject remembered facts from past chat sessions (semantic search when query available)
    if mode in ("morning_brief", "chat_reply", "nightly_brief") and params.get("include_memories", True):
        _semantic_queries = {
            "morning_brief": "morning energy goals health habits",
            "nightly_brief": "sleep workout recovery daily summary",
            "chat_reply": params.get("user_message"),
        }
        context["user_memories"] = await _get_user_memories(
            db, user_id, query=_semantic_queries.get(mode)
        )

    return context


def _summarize_rows(rows: list[dict], start: str, end: str) -> dict:
    rows = [r for r in rows if start <= r.get("metric_date", "") <= end]
    def stats(field, scale=1):
        vals = [float(r[field])/scale for r in rows if r.get(field) is not None]
        return {"avg": round(sum(vals)/len(vals), 1), "min": min(vals),
                "max": max(vals), "count": len(vals)} if vals else None
    fields = {"steps": "steps_total", "sleep": "sleep_minutes_total",
              "resting_hr": "resting_heart_rate_avg", "weight": "weight_latest"}
    coverage = {k: len({r["metric_date"] for r in rows if r.get(v) is not None}) for k,v in fields.items()}
    weights = [float(r["weight_latest"]) for r in rows if r.get("weight_latest") is not None]
    rolling = next((float(r["sleep_7d_avg"])/60 for r in reversed(rows)
                    if r.get("sleep_7d_avg") is not None), None)
    return {
        "range": {"start": start, "end": end},
        "days_with_data": len({r["metric_date"] for r in rows if any(r.get(v) is not None for v in fields.values())}),
        "coverage_by_metric": coverage,
        "latest_date_by_metric": {k: max((r["metric_date"] for r in rows if r.get(v) is not None), default=None) for k,v in fields.items()},
        "steps": stats("steps_total"),
        "sleep_hours": {"rolling_avg": round(rolling,2) if rolling is not None else None,
                        "nightly_stats": stats("sleep_minutes_total",60)},
        "resting_hr": stats("resting_heart_rate_avg"),
        "weight": {"latest": weights[-1], "change": round(weights[-1]-weights[0],2) if len(weights)>1 else None} if weights else None,
    }


def _get_summary(db: Client, user_id: str, days: int, tz: str | None = None) -> dict:
    today = _local_today(tz)
    start = (today-timedelta(days=days-1)).isoformat()
    end = today.isoformat()
    result = db.table("daily_metrics").select(
        "metric_date,steps_total,sleep_minutes_total,sleep_7d_avg,resting_heart_rate_avg,weight_latest"
    ).eq("user_id",user_id).gte("metric_date",start).lte("metric_date",end).order("metric_date").execute()
    return {"days": days, "today_is_partial": True, **_summarize_rows(result.data or [],start,end)}


def _get_last_sleep(db: Client, user_id: str, tz: str | None = None) -> dict | None:
    # Sleep aggregates are attributed to the local wake date; last night's
    # session must therefore end today, not merely be the latest stored row.
    today = _local_today(tz).isoformat()
    result = db.table("daily_metrics").select("metric_date,sleep_minutes_total,sleep_7d_avg").eq(
        "user_id",user_id).eq("metric_date",today).maybe_single().execute()
    row = result.data if result else None
    if not isinstance(row,dict) or row.get("sleep_minutes_total") is None:
        return None
    return {"date": today,"duration_hours": round(float(row["sleep_minutes_total"])/60,2),
            "rolling_7d_avg_hours": round(float(row["sleep_7d_avg"])/60,2) if row.get("sleep_7d_avg") is not None else None}


def _get_today(db: Client, user_id: str, tz: str | None = None) -> dict:
    today = _local_today(tz).isoformat()
    result = db.table("daily_metrics").select(
        "metric_date,steps_total,resting_heart_rate_avg,weight_latest"
    ).eq("user_id", user_id).eq("metric_date", today).maybe_single().execute()
    return (result.data if result is not None else None) or {}


def _calendar_streak(rows, today, goal):
    if goal is None:
        return {"steps_goal_streak_days": None, "goal": None, "reason": "No confirmed step goal"}
    by_date = {r["metric_date"]: r.get("steps_total") for r in rows}
    cursor = today
    # Today-to-date need not break an otherwise ongoing streak.
    if (by_date.get(cursor.isoformat()) or 0) < goal:
        cursor -= timedelta(days=1)
    streak = 0
    while by_date.get(cursor.isoformat()) is not None and by_date[cursor.isoformat()] >= goal:
        streak += 1
        cursor -= timedelta(days=1)
    return {"steps_goal_streak_days": streak, "goal": goal, "window_days": 30}


def _get_streaks(db: Client, user_id: str, tz: str | None = None, goal=None) -> dict:
    today = _local_today(tz)
    start = (today-timedelta(days=29)).isoformat()
    result = db.table("daily_metrics").select("metric_date,steps_total").eq(
        "user_id",user_id).gte("metric_date",start).lte("metric_date",today.isoformat()).order("metric_date").execute()
    return _calendar_streak(result.data or [],today,goal)


def _get_anomalies(db: Client, user_id: str, tz: str | None = None) -> list:
    since = (_local_today(tz) - timedelta(days=13)).isoformat()
    result = db.table("daily_metrics").select(
        "metric_date,steps_total,resting_heart_rate_avg,sleep_minutes_total"
    ).eq("user_id", user_id).gte("metric_date", since).lte("metric_date", _local_today(tz).isoformat()).order("metric_date").execute()
    rows = result.data or []

    anomalies = []
    steps_vals = [r["steps_total"] for r in rows if r.get("steps_total") is not None]
    hr_vals = [r["resting_heart_rate_avg"] for r in rows if r.get("resting_heart_rate_avg")]

    if steps_vals:
        avg_steps = sum(steps_vals) / len(steps_vals)
        for r in rows:
            s = r.get("steps_total")
            if s is not None and s < avg_steps * 0.5:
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
            "weekly_schedule,short_term_goals,long_term_goals,sleep_goal_hours,wake_time,bedtime,step_goal"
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
