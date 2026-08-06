import uuid
from datetime import datetime, timezone, timedelta
from collections import defaultdict

from fastapi import APIRouter, Depends, Query, Body, HTTPException, Response
from app.api.deps import get_current_user, get_db
from app.services.data_queries import (
    get_sleep_summary,
    get_steps_summary,
    get_hr_summary,
    get_weight_summary,
)
from app.schemas.data import (
    BodyFatPoint,
    DailyMetricPoint,
    IntradayPoint,
    OverviewResponse,
    StepsDailyResponse,
    StepsIntradayResponse,
    HeartDailyResponse,
    HeartIntradayResponse,
    WorkoutsResponse,
    SleepResponse,
    WeightResponse,
    CorrelationsResponse,
    CreateWorkoutRequest,
    WorkoutCreatedResponse,
    UpdateWorkoutRequest,
)

router = APIRouter(prefix="/api", tags=["data"])


def _recompute_daily_workout_metrics(user_id: str, db, dates: list) -> None:
    for d in set(dates):
        date_str = d.strftime("%Y-%m-%d") if hasattr(d, "strftime") else str(d)[:10]
        rows = db.table("sessions").select("duration_minutes").eq(
            "user_id", user_id
        ).eq("session_type", "workout").gte(
            "start_time", f"{date_str}T00:00:00"
        ).lte("start_time", f"{date_str}T23:59:59").execute().data or []
        count = len(rows)
        minutes = round(sum(r["duration_minutes"] or 0 for r in rows), 1)
        db.table("daily_metrics").upsert({
            "user_id": user_id,
            "metric_date": date_str,
            "workout_count": count,
            "workout_minutes_total": minutes,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }, on_conflict="user_id,metric_date").execute()


def _parse_range(range_str: str) -> int:
    mapping = {"7d": 7, "30d": 30, "90d": 90, "180d": 180, "365d": 365, "all": 365}
    return mapping.get(range_str, 30)


def _date_range_bounds(days: int) -> tuple[str, str]:
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=days - 1)
    return str(start), str(end)


@router.get("/overview", response_model=OverviewResponse)
async def get_overview(range: str = Query("30d"), user: dict = Depends(get_current_user)):
    days = _parse_range(range)
    start_date, end_date = _date_range_bounds(days)
    user_id = user["id"]
    db = get_db()

    rows = db.table("daily_metrics").select(
        "metric_date,steps_total,steps_7d_avg,workout_count,workout_minutes_total,"
        "sleep_minutes_total,sleep_7d_avg,resting_heart_rate_avg,weight_latest,body_fat_pct"
    ).eq("user_id", user_id).gte("metric_date", start_date).lte("metric_date", end_date).order("metric_date").execute().data or []

    sleep_summary = get_sleep_summary(db, user_id, days)
    sleep_7d_avg_min = sleep_summary["sleep_7d_avg_minutes"] or 0.0
    sleep_7d_avg_hours = round(sleep_7d_avg_min / 60, 2)

    hr_summary = get_hr_summary(db, user_id, days)
    rhr_latest = hr_summary["latest"]
    rhr_stats = hr_summary["stats"]
    rhr_7d_avg = rhr_stats["avg"] if rhr_stats else None

    weight_summary = get_weight_summary(db, user_id, days)
    weight_latest = weight_summary["latest"]
    weight_change = weight_summary["change"]

    # Latest body fat % and BMI (derived from weight + user height)
    bf_latest = next((float(r["body_fat_pct"]) for r in reversed(rows) if r.get("body_fat_pct")), None)
    user_row = db.table("users").select("height_cm").eq("id", user_id).maybe_single().execute()
    height_cm = (user_row.data or {}).get("height_cm") if user_row else None
    bmi_latest: float | None = None
    if weight_latest and height_cm and float(height_cm) > 0:
        h_m = float(height_cm) / 100
        bmi_latest = round(float(weight_latest) / (h_m ** 2), 1)

    steps_total = sum(r.get("steps_total") or 0 for r in rows)
    steps_7d = next((float(r["steps_7d_avg"]) for r in reversed(rows) if r.get("steps_7d_avg")), 0.0)
    steps_30d = round(steps_total / days, 1) if days else 0.0
    workouts_count = sum(r.get("workout_count") or 0 for r in rows)
    workout_minutes = [r.get("workout_minutes_total") or 0 for r in rows if r.get("workout_count")]
    workout_min_avg = round(sum(workout_minutes) / len(workout_minutes), 1) if workout_minutes else 0.0

    return OverviewResponse(
        range_days=days,
        steps_total=steps_total,
        steps_7d_avg=steps_7d or 0.0,
        steps_30d_avg=steps_30d,
        workouts_count=workouts_count,
        workout_minutes_avg=workout_min_avg,
        sleep_7d_avg_hours=sleep_7d_avg_hours,
        resting_hr_latest=rhr_latest,
        resting_hr_7d_avg=rhr_7d_avg,
        weight_latest=weight_latest,
        weight_change_30d=weight_change,
        body_fat_pct_latest=bf_latest,
        bmi_latest=bmi_latest,
        anomalies=[],
        correlations=[],
    )


@router.get("/steps/daily", response_model=StepsDailyResponse)
async def get_steps_daily(range: str = Query("365d"), user: dict = Depends(get_current_user)):
    days = _parse_range(range)
    start_date, end_date = _date_range_bounds(days)
    db = get_db()

    rows = db.table("daily_metrics").select(
        "metric_date,steps_total,steps_7d_avg"
    ).eq("user_id", user["id"]).gte("metric_date", start_date).lte("metric_date", end_date).order("metric_date").execute().data or []

    data = [DailyMetricPoint(date=r["metric_date"], value=r.get("steps_total")) for r in rows]
    rolling_7d = [DailyMetricPoint(date=r["metric_date"], value=r.get("steps_7d_avg")) for r in rows]

    steps_by_date = {r["metric_date"]: r.get("steps_total") for r in rows}
    dates_sorted = sorted(steps_by_date.keys())
    rolling_30d = []
    for i, date in enumerate(dates_sorted):
        window = [steps_by_date[d] for d in dates_sorted[max(0, i - 29): i + 1] if steps_by_date[d] is not None]
        rolling_30d.append(DailyMetricPoint(date=date, value=round(sum(window) / len(window), 1) if window else None))

    return StepsDailyResponse(range_days=days, data=data, rolling_7d=rolling_7d, rolling_30d=rolling_30d)


@router.get("/steps/intraday", response_model=StepsIntradayResponse)
async def get_steps_intraday(date: str = Query(...), user: dict = Depends(get_current_user)):
    db = get_db()

    rows = db.table("samples").select(
        "sample_time,value_numeric"
    ).eq("user_id", user["id"]).eq("sample_type", "step_interval").gte("sample_time", f"{date}T00:00:00+00:00").lt("sample_time", f"{date}T23:59:59+00:00").order("sample_time").execute().data or []

    data = [IntradayPoint(time=r["sample_time"], value=r["value_numeric"]) for r in rows]
    cumulative = []
    running = 0.0
    for pt in data:
        running += pt.value
        cumulative.append(IntradayPoint(time=pt.time, value=running))

    return StepsIntradayResponse(date=date, data=data, cumulative=cumulative)


@router.get("/heart/daily", response_model=HeartDailyResponse)
async def get_heart_daily(range: str = Query("365d"), user: dict = Depends(get_current_user)):
    days = _parse_range(range)
    start_date, end_date = _date_range_bounds(days)
    db = get_db()

    rows = db.table("daily_metrics").select(
        "metric_date,resting_heart_rate_avg,heart_rate_avg,heart_rate_max"
    ).eq("user_id", user["id"]).gte("metric_date", start_date).lte("metric_date", end_date).order("metric_date").execute().data or []

    resting = [DailyMetricPoint(date=r["metric_date"], value=r.get("resting_heart_rate_avg")) for r in rows]
    average = [DailyMetricPoint(date=r["metric_date"], value=r.get("heart_rate_avg")) for r in rows]
    maximum = [DailyMetricPoint(date=r["metric_date"], value=r.get("heart_rate_max")) for r in rows]

    return HeartDailyResponse(range_days=days, resting=resting, average=average, maximum=maximum)


@router.get("/heart/intraday", response_model=HeartIntradayResponse)
async def get_heart_intraday(date: str = Query(...), user: dict = Depends(get_current_user)):
    db = get_db()

    rows = db.table("samples").select(
        "sample_time,value_numeric"
    ).eq("user_id", user["id"]).eq("sample_type", "heart_rate").gte("sample_time", f"{date}T00:00:00+00:00").lt("sample_time", f"{date}T23:59:59+00:00").order("sample_time").execute().data or []

    data = [IntradayPoint(time=r["sample_time"], value=r["value_numeric"]) for r in rows]
    return HeartIntradayResponse(date=date, data=data)


@router.get("/workouts", response_model=WorkoutsResponse)
async def get_workouts(range: str = Query("365d"), user: dict = Depends(get_current_user)):
    days = _parse_range(range)
    start_date, end_date = _date_range_bounds(days)
    start_dt = f"{start_date}T00:00:00+00:00"
    end_dt = f"{end_date}T23:59:59+00:00"
    db = get_db()

    rows = db.table("sessions").select(
        "source_id,title,start_time,end_time,duration_minutes,summary_json"
    ).eq("user_id", user["id"]).eq("session_type", "workout").gte("start_time", start_dt).lte("start_time", end_dt).order("start_time").execute().data or []

    sessions = [
        {
            "id": r["source_id"],
            "title": r["title"],
            "start_time": r["start_time"],
            "end_time": r["end_time"],
            "duration_minutes": r["duration_minutes"],
            "activity_name": (r.get("summary_json") or {}).get("activity_name") or r["title"] or "",
        }
        for r in rows
    ]

    weekly: dict[str, float] = defaultdict(float)
    for r in rows:
        week = datetime.fromisoformat(r["start_time"].replace("Z", "+00:00")).strftime("%Y-W%V")
        weekly[week] += r.get("duration_minutes") or 0
    weekly_load = [{"week": w, "minutes": round(m, 1)} for w, m in sorted(weekly.items())]

    type_counts: dict[str, int] = defaultdict(int)
    for s in sessions:
        type_counts[s["activity_name"]] += 1
    type_distribution = [{"activity": k, "count": v} for k, v in sorted(type_counts.items(), key=lambda x: -x[1])]

    return WorkoutsResponse(range_days=days, sessions=sessions, weekly_load=weekly_load, type_distribution=type_distribution)


@router.post("/workouts", response_model=WorkoutCreatedResponse, status_code=201)
async def create_workout(body: CreateWorkoutRequest, user: dict = Depends(get_current_user)):
    db = get_db()
    user_id = user["id"]

    new_start = body.start_time.isoformat()
    new_end = body.end_time.isoformat()

    overlapping = db.table("sessions").select("source_id").eq(
        "user_id", user_id
    ).eq("session_type", "workout").not_.like("source_id", "manual-%").lt(
        "start_time", new_end
    ).gt("end_time", new_start).execute().data or []

    if overlapping:
        raise HTTPException(
            status_code=409,
            detail="A synced workout already covers this time window. Delete the overlap or adjust the times.",
        )

    source_id = f"manual-{uuid.uuid4()}"
    duration_minutes = (body.end_time - body.start_time).total_seconds() / 60

    db.table("sessions").insert({
        "user_id": user_id,
        "source_id": source_id,
        "session_type": "workout",
        "title": body.activity_name,
        "start_time": new_start,
        "end_time": new_end,
        "duration_minutes": round(duration_minutes, 1),
        "summary_json": {"activity_name": body.activity_name},
    }).execute()

    _recompute_daily_workout_metrics(user_id, db, [body.start_time.date()])

    return WorkoutCreatedResponse(
        id=source_id,
        source_id=source_id,
        activity_name=body.activity_name,
        start_time=body.start_time,
        end_time=body.end_time,
        duration_minutes=round(duration_minutes, 1),
    )


@router.patch("/workouts/{source_id:path}", status_code=200)
async def update_workout(source_id: str, body: UpdateWorkoutRequest, user: dict = Depends(get_current_user)):
    db = get_db()
    rows = db.table("sessions").select(
        "source_id,title,start_time,end_time,duration_minutes,summary_json"
    ).eq("user_id", user["id"]).eq("source_id", source_id).eq("session_type", "workout").execute().data or []

    if not rows:
        raise HTTPException(status_code=404, detail="Workout not found.")

    row = rows[0]
    old_date = row["start_time"][:10]
    updates: dict = {}

    activity_name = body.activity_name if body.activity_name else None
    if activity_name:
        updates["title"] = activity_name
        summary = dict(row.get("summary_json") or {})
        summary["activity_name"] = activity_name
        updates["summary_json"] = summary

    new_start = body.start_time or datetime.fromisoformat(row["start_time"].replace("Z", "+00:00"))
    new_end = body.end_time or datetime.fromisoformat(row["end_time"].replace("Z", "+00:00"))

    if body.start_time:
        updates["start_time"] = body.start_time.isoformat()
    if body.end_time:
        updates["end_time"] = body.end_time.isoformat()
    if body.start_time or body.end_time:
        updates["duration_minutes"] = round((new_end - new_start).total_seconds() / 60, 1)

    if updates:
        db.table("sessions").update(updates).eq("user_id", user["id"]).eq("source_id", source_id).execute()

    new_date = body.start_time.date() if body.start_time else old_date
    _recompute_daily_workout_metrics(user["id"], db, [old_date, new_date])

    updated = db.table("sessions").select(
        "source_id,title,start_time,end_time,duration_minutes,summary_json"
    ).eq("user_id", user["id"]).eq("source_id", source_id).execute().data[0]

    return {
        "id": updated["source_id"],
        "title": updated["title"],
        "activity_name": (updated.get("summary_json") or {}).get("activity_name") or updated["title"] or "",
        "start_time": updated["start_time"],
        "end_time": updated["end_time"],
        "duration_minutes": updated["duration_minutes"],
    }


@router.delete("/workouts/{source_id:path}", status_code=204)
async def delete_workout(source_id: str, user: dict = Depends(get_current_user)):
    if not source_id.startswith("manual-"):
        raise HTTPException(status_code=403, detail="Only manually logged workouts can be deleted.")
    db = get_db()
    user_id = user["id"]
    row = db.table("sessions").select("start_time").eq("user_id", user_id).eq("source_id", source_id).execute().data
    affected_date = row[0]["start_time"][:10] if row else None
    db.table("sessions").delete().eq("user_id", user_id).eq("source_id", source_id).execute()
    if affected_date:
        _recompute_daily_workout_metrics(user_id, db, [affected_date])
    return Response(status_code=204)


@router.get("/sleep", response_model=SleepResponse)
async def get_sleep(range: str = Query("365d"), user: dict = Depends(get_current_user)):
    days = _parse_range(range)
    start_date, end_date = _date_range_bounds(days)
    start_dt = f"{start_date}T00:00:00+00:00"
    end_dt = f"{end_date}T23:59:59+00:00"
    db = get_db()

    session_rows = db.table("sessions").select(
        "source_id,title,start_time,end_time,duration_minutes"
    ).eq("user_id", user["id"]).eq("session_type", "sleep").gte("start_time", start_dt).lte("start_time", end_dt).order("start_time").execute().data or []

    daily_rows = db.table("daily_metrics").select(
        "metric_date,sleep_minutes_total"
    ).eq("user_id", user["id"]).gte("metric_date", start_date).lte("metric_date", end_date).order("metric_date").execute().data or []

    sessions = [
        {
            "id": r["source_id"],
            "title": r["title"],
            "start_time": r["start_time"],
            "end_time": r["end_time"],
            "duration_minutes": r["duration_minutes"],
            "duration_hours": round((r["duration_minutes"] or 0) / 60, 2),
        }
        for r in session_rows
    ]

    daily_duration = [
        DailyMetricPoint(date=r["metric_date"], value=r.get("sleep_minutes_total"))
        for r in daily_rows
    ]

    return SleepResponse(range_days=days, sessions=sessions, daily_duration=daily_duration)


@router.get("/weight", response_model=WeightResponse)
async def get_weight(range: str = Query("365d"), user: dict = Depends(get_current_user)):
    days = _parse_range(range)
    start_date, end_date = _date_range_bounds(days)
    user_id = user["id"]
    db = get_db()

    rows = db.table("daily_metrics").select(
        "metric_date,weight_latest,weight_7d_avg,body_fat_pct,body_fat_7d_avg"
    ).eq("user_id", user_id).gte("metric_date", start_date).lte("metric_date", end_date).order("metric_date").execute().data or []

    # BMI per day (requires height from users table)
    user_row = db.table("users").select("height_cm").eq("id", user_id).maybe_single().execute()
    height_cm = (user_row.data or {}).get("height_cm") if user_row else None
    h_m = float(height_cm) / 100 if height_cm and float(height_cm) > 0 else None

    data = [DailyMetricPoint(date=r["metric_date"], value=r.get("weight_latest")) for r in rows]
    rolling_7d = [DailyMetricPoint(date=r["metric_date"], value=r.get("weight_7d_avg")) for r in rows]
    body_fat = [
        BodyFatPoint(
            date=r["metric_date"],
            body_fat_pct=r.get("body_fat_pct"),
            body_fat_7d_avg=r.get("body_fat_7d_avg"),
            bmi=round(float(r["weight_latest"]) / (h_m ** 2), 1)
                if h_m and r.get("weight_latest") else None,
        )
        for r in rows
    ]

    return WeightResponse(range_days=days, data=data, rolling_7d=rolling_7d, body_fat=body_fat)


@router.get("/user/profile")
async def get_user_profile(user: dict = Depends(get_current_user)):
    db = get_db()
    row = db.table("users").select("height_cm").eq("id", user["id"]).maybe_single().execute()
    height_cm = (row.data or {}).get("height_cm") if row else None
    return {"height_cm": float(height_cm) if height_cm else None}


@router.put("/user/height")
async def update_user_height(
    height_cm: float = Body(..., embed=True),
    user: dict = Depends(get_current_user),
):
    if height_cm <= 0 or height_cm > 300:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail="height_cm must be between 1 and 300")
    db = get_db()
    db.table("users").update({"height_cm": height_cm}).eq("id", user["id"]).execute()
    return {"height_cm": height_cm}


@router.get("/correlations", response_model=CorrelationsResponse)
async def get_correlations(range: str = Query("90d"), user: dict = Depends(get_current_user)):
    days = _parse_range(range)
    # Fetch one extra day to enable next-day pair calculations
    start_date, end_date = _date_range_bounds(days + 1)
    db = get_db()

    rows = db.table("daily_metrics").select(
        "metric_date,steps_total,sleep_minutes_total,resting_heart_rate_avg,weight_latest"
    ).eq("user_id", user["id"]).gte("metric_date", start_date).lte("metric_date", end_date).order("metric_date").execute().data or []

    by_date = {r["metric_date"]: r for r in rows}
    dates = sorted(by_date.keys())

    sleep_vs_steps = []
    sleep_vs_rhr = []
    steps_vs_weight = []

    for i, date in enumerate(dates[:-1]):
        next_date = dates[i + 1]
        today = by_date[date]
        tomorrow = by_date[next_date]

        sleep = today.get("sleep_minutes_total")
        next_steps = tomorrow.get("steps_total")
        next_rhr = tomorrow.get("resting_heart_rate_avg")
        weight = today.get("weight_latest")
        steps = today.get("steps_total")

        if sleep is not None and next_steps is not None:
            sleep_vs_steps.append({"date": date, "sleep_hours": round(sleep / 60, 2), "next_day_steps": next_steps})
        if sleep is not None and next_rhr is not None:
            sleep_vs_rhr.append({"date": date, "sleep_hours": round(sleep / 60, 2), "next_day_rhr": next_rhr})
        if steps is not None and weight is not None:
            steps_vs_weight.append({"date": date, "steps": steps, "weight_kg": weight})

    return CorrelationsResponse(
        range_days=days,
        sleep_vs_next_day_steps=sleep_vs_steps,
        sleep_vs_next_day_rhr=sleep_vs_rhr,
        workout_vs_next_day_rhr=[],
        steps_vs_weight_30d=steps_vs_weight,
    )
