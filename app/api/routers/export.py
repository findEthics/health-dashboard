import csv
import io
import json
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from app.api.deps import get_current_user, get_db

router = APIRouter(prefix="/api/export", tags=["export"])

_METRICS = {"steps", "heart", "sleep", "workouts", "weight"}
_FORMATS = {"json", "csv"}


def _parse_range(range_str: str) -> int:
    mapping = {"7d": 7, "30d": 30, "90d": 90, "180d": 180, "365d": 365, "all": 365}
    return mapping.get(range_str, 30)


def _date_range_bounds(days: int) -> tuple[str, str]:
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=days - 1)
    return str(start), str(end)


def _fetch_steps(db, user_id: str, start_date: str, end_date: str) -> list[dict]:
    rows = (
        db.table("daily_metrics")
        .select("metric_date,steps_total,steps_7d_avg")
        .eq("user_id", user_id)
        .gte("metric_date", start_date)
        .lte("metric_date", end_date)
        .order("metric_date")
        .execute()
        .data
        or []
    )
    return [
        {
            "date": r["metric_date"],
            "steps_total": r.get("steps_total"),
            "steps_7d_avg": r.get("steps_7d_avg"),
        }
        for r in rows
    ]


def _fetch_heart(db, user_id: str, start_date: str, end_date: str) -> list[dict]:
    rows = (
        db.table("daily_metrics")
        .select("metric_date,resting_heart_rate_avg,heart_rate_avg,heart_rate_max")
        .eq("user_id", user_id)
        .gte("metric_date", start_date)
        .lte("metric_date", end_date)
        .order("metric_date")
        .execute()
        .data
        or []
    )
    return [
        {
            "date": r["metric_date"],
            "resting_hr": r.get("resting_heart_rate_avg"),
            "avg_hr": r.get("heart_rate_avg"),
            "max_hr": r.get("heart_rate_max"),
        }
        for r in rows
    ]


def _fetch_sleep(db, user_id: str, start_date: str, end_date: str) -> list[dict]:
    start_dt = f"{start_date}T00:00:00+00:00"
    end_dt = f"{end_date}T23:59:59+00:00"
    rows = (
        db.table("sessions")
        .select("source_id,title,start_time,end_time,duration_minutes")
        .eq("user_id", user_id)
        .eq("session_type", "sleep")
        .gte("start_time", start_dt)
        .lte("start_time", end_dt)
        .order("start_time")
        .execute()
        .data
        or []
    )
    return [
        {
            "id": r["source_id"],
            "title": r.get("title"),
            "start_time": r["start_time"],
            "end_time": r["end_time"],
            "duration_minutes": r.get("duration_minutes"),
            "duration_hours": round((r.get("duration_minutes") or 0) / 60, 2),
        }
        for r in rows
    ]


def _fetch_workouts(db, user_id: str, start_date: str, end_date: str) -> list[dict]:
    start_dt = f"{start_date}T00:00:00+00:00"
    end_dt = f"{end_date}T23:59:59+00:00"
    rows = (
        db.table("sessions")
        .select("source_id,title,start_time,end_time,duration_minutes,summary_json")
        .eq("user_id", user_id)
        .eq("session_type", "workout")
        .gte("start_time", start_dt)
        .lte("start_time", end_dt)
        .order("start_time")
        .execute()
        .data
        or []
    )
    return [
        {
            "id": r["source_id"],
            "title": r.get("title"),
            "activity": (r.get("summary_json") or {}).get("activity_name", r.get("title")),
            "start_time": r["start_time"],
            "end_time": r["end_time"],
            "duration_minutes": r.get("duration_minutes"),
        }
        for r in rows
    ]


def _fetch_weight(db, user_id: str, start_date: str, end_date: str) -> list[dict]:
    rows = (
        db.table("daily_metrics")
        .select("metric_date,weight_latest,weight_7d_avg")
        .eq("user_id", user_id)
        .gte("metric_date", start_date)
        .lte("metric_date", end_date)
        .order("metric_date")
        .execute()
        .data
        or []
    )
    return [
        {
            "date": r["metric_date"],
            "weight_kg": r.get("weight_latest"),
            "weight_7d_avg_kg": r.get("weight_7d_avg"),
        }
        for r in rows
    ]


_FETCHERS = {
    "steps": _fetch_steps,
    "heart": _fetch_heart,
    "sleep": _fetch_sleep,
    "workouts": _fetch_workouts,
    "weight": _fetch_weight,
}


def _to_csv(records: list[dict]) -> str:
    if not records:
        return ""
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=records[0].keys())
    writer.writeheader()
    writer.writerows(records)
    return output.getvalue()


@router.get("/{metric}")
async def export_metric(
    metric: str,
    format: str = Query("json", pattern="^(json|csv)$"),
    range: str = Query("30d"),
    user: dict = Depends(get_current_user),
):
    if metric not in _METRICS:
        raise HTTPException(status_code=404, detail=f"Unknown metric '{metric}'. Valid: {sorted(_METRICS)}")

    days = _parse_range(range)
    start_date, end_date = _date_range_bounds(days)
    db = get_db()
    records = _FETCHERS[metric](db, user["id"], start_date, end_date)

    filename = f"{metric}_{start_date}_{end_date}"

    if format == "csv":
        content = _to_csv(records)
        return Response(
            content=content,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}.csv"'},
        )

    payload = {
        "metric": metric,
        "range_days": days,
        "start_date": start_date,
        "end_date": end_date,
        "record_count": len(records),
        "data": records,
    }
    return Response(
        content=json.dumps(payload, default=str),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}.json"'},
    )
