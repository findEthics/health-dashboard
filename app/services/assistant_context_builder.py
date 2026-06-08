from datetime import datetime, timezone, timedelta
from supabase import Client


async def build_context(user_id: str, mode: str, params: dict, db: Client) -> dict:
    now = datetime.now(timezone.utc)
    context = {
        "generated_at": now.isoformat(),
        "mode": mode,
        "windows": {},
    }

    if mode in ("morning_brief", "chat_reply", "nightly_brief"):
        context["windows"]["7d"] = _get_summary(db, user_id, 7)
        context["windows"]["30d"] = _get_summary(db, user_id, 30)
        context["windows"]["last_night"] = _get_last_sleep(db, user_id)
        context["windows"]["today"] = _get_today(db, user_id)

    elif mode == "weekly_coach":
        context["windows"]["14d"] = _get_summary(db, user_id, 14)
        context["windows"]["streaks"] = _get_streaks(db, user_id)
        context["windows"]["anomalies"] = _get_anomalies(db, user_id)

    elif mode == "chart_explainer":
        context["chart_data"] = params.get("chart_data")
        start = params.get("start", (now - timedelta(days=30)).date().isoformat())
        end = params.get("end", now.date().isoformat())
        context["windows"]["context_range"] = _get_range_summary(db, user_id, start, end)

    return context


def _get_summary(db: Client, user_id: str, days: int) -> dict:
    since = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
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

    # Use the pre-aggregated sleep_7d_avg from the most recent row — this matches
    # what the Overview card shows and is more reliable than computing from raw nightly
    # values, which can include partial-sync days.
    latest_7d_avg_min = next(
        (float(r["sleep_7d_avg"]) for r in reversed(rows) if r.get("sleep_7d_avg")), None
    )
    sleep_7d_avg_hours = round(latest_7d_avg_min / 60, 2) if latest_7d_avg_min else None
    sleep_nightly = _stats([float(r["sleep_minutes_total"]) / 60 for r in rows if r.get("sleep_minutes_total")])

    return {
        "days": days,
        "steps": steps,
        "sleep_hours": {
            "rolling_avg": sleep_7d_avg_hours,
            "nightly_stats": sleep_nightly,
        },
        "resting_hr": hr,
        "weight": {"latest": weights[-1], "change": round(weights[-1] - weights[0], 2)} if len(weights) >= 2 else None,
    }


def _get_last_sleep(db: Client, user_id: str) -> dict | None:
    # Look back up to 3 days to find the most recent night with sleep data recorded.
    # Yesterday is preferred; today's row often has no sleep_minutes_total yet.
    # Also fetch sleep_7d_avg from today's row so the model can compare last night vs rolling avg.
    since = (datetime.now(timezone.utc) - timedelta(days=3)).date().isoformat()
    result = db.table("daily_metrics").select(
        "metric_date,sleep_minutes_total,sleep_7d_avg"
    ).eq("user_id", user_id).gte("metric_date", since).not_.is_(
        "sleep_minutes_total", "null"
    ).order("metric_date", desc=True).limit(1).execute()
    rows = result.data or []
    if not rows:
        return None
    r = rows[0]

    # Get today's rolling avg separately (today's row won't have sleep_minutes_total yet)
    today = datetime.now(timezone.utc).date().isoformat()
    today_result = db.table("daily_metrics").select(
        "sleep_7d_avg"
    ).eq("user_id", user_id).eq("metric_date", today).maybe_single().execute()
    today_7d_avg_min = (today_result.data or {}).get("sleep_7d_avg") if today_result else None
    rolling_avg_hours = round(float(today_7d_avg_min) / 60, 2) if today_7d_avg_min else None

    return {
        "date": r.get("metric_date"),
        "duration_hours": round(float(r["sleep_minutes_total"]) / 60, 2) if r.get("sleep_minutes_total") else None,
        "rolling_7d_avg_hours": rolling_avg_hours,
    }


def _get_today(db: Client, user_id: str) -> dict:
    today = datetime.now(timezone.utc).date().isoformat()
    result = db.table("daily_metrics").select(
        "steps_total,resting_heart_rate_avg,weight_latest"
    ).eq("user_id", user_id).eq("metric_date", today).maybe_single().execute()
    return (result.data if result is not None else None) or {}


def _get_streaks(db: Client, user_id: str) -> dict:
    since = (datetime.now(timezone.utc) - timedelta(days=14)).date().isoformat()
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


def _get_anomalies(db: Client, user_id: str) -> list:
    since = (datetime.now(timezone.utc) - timedelta(days=14)).date().isoformat()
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
