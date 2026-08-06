from datetime import datetime, timedelta, timezone

from supabase import Client


def get_sleep_summary(db: Client, user_id: str, days: int) -> dict:
    """
    Fetch sleep aggregates for the given time window.
    Returns:
      {
        "sleep_7d_avg_minutes": float or None,
        "nightly_stats": {"avg": float, "min": float, "max": float, "count": int} or None,
      }
    """
    since = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
    result = db.table("daily_metrics").select(
        "metric_date,sleep_minutes_total,sleep_7d_avg"
    ).eq("user_id", user_id).gte("metric_date", since).order("metric_date").execute()
    rows = result.data or []

    latest_7d_avg_min = next(
        (float(r["sleep_7d_avg"]) for r in reversed(rows) if r.get("sleep_7d_avg")), None
    )

    nightly_vals = [r.get("sleep_minutes_total") for r in rows if r.get("sleep_minutes_total")]
    nightly_stats = None
    if nightly_vals:
        nightly_stats = {
            "avg": round(sum(nightly_vals) / len(nightly_vals), 1),
            "min": min(nightly_vals),
            "max": max(nightly_vals),
            "count": len(nightly_vals),
        }

    return {
        "sleep_7d_avg_minutes": latest_7d_avg_min,
        "nightly_stats": nightly_stats,
    }


def get_steps_summary(db: Client, user_id: str, days: int) -> dict:
    """
    Fetch steps aggregates for the given time window.
    Returns:
      {
        "total": int,
        "avg": float,
        "stats": {"avg": float, "min": int, "max": int, "count": int} or None,
      }
    """
    since = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
    result = db.table("daily_metrics").select(
        "metric_date,steps_total"
    ).eq("user_id", user_id).gte("metric_date", since).order("metric_date").execute()
    rows = result.data or []

    daily_vals = [r.get("steps_total") for r in rows if r.get("steps_total")]
    total = sum(v for v in daily_vals)
    avg = round(total / days, 1) if days else 0.0

    stats = None
    if daily_vals:
        stats = {
            "avg": round(sum(daily_vals) / len(daily_vals), 1),
            "min": min(daily_vals),
            "max": max(daily_vals),
            "count": len(daily_vals),
        }

    return {
        "total": total,
        "avg": avg,
        "stats": stats,
    }


def get_hr_summary(db: Client, user_id: str, days: int) -> dict:
    """
    Fetch resting heart rate aggregates for the given time window.
    Returns:
      {
        "latest": float or None,
        "stats": {"avg": float, "min": float, "max": float, "count": int} or None,
      }
    """
    since = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
    result = db.table("daily_metrics").select(
        "metric_date,resting_heart_rate_avg"
    ).eq("user_id", user_id).gte("metric_date", since).order("metric_date").execute()
    rows = result.data or []

    latest = next(
        (r["resting_heart_rate_avg"] for r in reversed(rows) if r.get("resting_heart_rate_avg")), None
    )

    vals = [r["resting_heart_rate_avg"] for r in rows if r.get("resting_heart_rate_avg")]
    stats = None
    if vals:
        stats = {
            "avg": round(sum(vals) / len(vals), 1),
            "min": min(vals),
            "max": max(vals),
            "count": len(vals),
        }

    return {
        "latest": latest,
        "stats": stats,
    }


def get_weight_summary(db: Client, user_id: str, days: int) -> dict:
    """
    Fetch weight aggregates for the given time window.
    Returns:
      {
        "latest": float or None,
        "earliest": float or None,
        "change": float or None,
      }
    """
    since = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
    result = db.table("daily_metrics").select(
        "metric_date,weight_latest"
    ).eq("user_id", user_id).gte("metric_date", since).order("metric_date").execute()
    rows = result.data or []

    weights = [r.get("weight_latest") for r in rows if r.get("weight_latest")]

    latest = weights[-1] if weights else None
    earliest = weights[0] if weights else None
    change = round(latest - earliest, 2) if latest and earliest else None

    return {
        "latest": latest,
        "earliest": earliest,
        "change": change,
    }


def get_last_sleep(db: Client, user_id: str) -> dict | None:
    """
    Fetch the most recent night with sleep data (up to 3 days back).
    Returns:
      {
        "date": str (ISO date),
        "duration_hours": float or None,
        "rolling_7d_avg_hours": float or None,
      }
      or None if no recent sleep found.
    """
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
