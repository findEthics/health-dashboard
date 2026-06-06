import asyncio
import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

from app.services.google_fitness_client import GoogleFitnessClient
from app.services.encryption import encrypt
from app.services.exceptions import TokenRefreshError
from app.services.alerting import send_token_refresh_alert
from app.api.deps import get_db
from app.config import get_settings

logger = logging.getLogger(__name__)

# Google Fitness activity type integer → human-readable name
ACTIVITY_TYPE_NAMES = {
    0: "In Vehicle", 1: "Biking", 2: "On Foot", 3: "Still", 4: "Unknown",
    5: "Tilting", 7: "Walking", 8: "Running", 9: "Aerobics", 10: "Badminton",
    11: "Baseball", 12: "Basketball", 13: "Biathlon", 14: "Handbiking",
    15: "Mountain Biking", 16: "Road Biking", 17: "Spinning", 18: "Stationary Biking",
    19: "Utility Biking", 20: "Boxing", 21: "Calisthenics", 22: "Circuit Training",
    23: "Cricket", 24: "Dancing", 25: "Elliptical", 26: "Fencing",
    27: "Football (American)", 28: "Football (Australian)", 29: "Football (Soccer)",
    30: "Frisbee", 31: "Gardening", 32: "Golf", 33: "Gymnastics", 34: "Handball",
    35: "Hiking", 36: "Hockey", 37: "Horseback Riding", 38: "Housework",
    39: "Jumping Rope", 40: "Kayaking", 41: "Kettlebell Training", 42: "Kickboxing",
    43: "Kitesurfing", 44: "Martial Arts", 45: "Meditation", 46: "Mixed Martial Arts",
    47: "P90X", 48: "Paragliding", 49: "Pilates", 50: "Polo", 51: "Racquetball",
    52: "Rock Climbing", 53: "Rowing", 54: "Rowing Machine", 55: "Rugby",
    56: "Jogging", 57: "Running on Treadmill", 58: "Sailing", 59: "Scuba Diving",
    60: "Skateboarding", 61: "Skating", 62: "Cross Skating", 63: "Indoor Skating",
    64: "Inline Skating", 65: "Skiing", 66: "Cross-country Skiing",
    67: "Downhill Skiing", 68: "Kite Skiing", 69: "Roller Skiing", 70: "Sledding",
    71: "Stair Climbing", 73: "Snowboarding", 74: "Snowmobile", 75: "Snowshoeing",
    76: "Squash", 77: "Stair Climbing Machine", 78: "Stand-up Paddleboarding",
    79: "Strength Training", 80: "Surfing", 81: "Swimming", 82: "Swimming (Pool)",
    83: "Swimming (Open Water)", 84: "Table Tennis", 85: "Team Sports",
    86: "Tennis", 87: "Treadmill", 88: "Volleyball", 89: "Volleyball (Beach)",
    90: "Volleyball (Indoor)", 91: "Wakeboarding", 92: "Walking (Fitness)",
    93: "Nording Walking", 94: "Treadmill Walking", 95: "Water Polo",
    96: "Weightlifting", 97: "Wheelchair", 98: "Windsurfing", 99: "Yoga",
    100: "Zumba", 108: "Diving", 109: "Ergometer", 110: "Ice Skating",
    111: "Indoor Cycling", 112: "Indoor Running", 113: "Indoor Rowing",
    114: "Stair Climbing", 115: "Stand-up Paddle Boarding", 116: "Strength Training",
}


class SyncService:

    @staticmethod
    async def run_initial_backfill_task(user_id: str, access_token: str) -> None:
        """Background task: full historical backfill for all synced domains."""
        db = get_db()
        now = datetime.now(timezone.utc)
        window_start = datetime(2015, 1, 1, tzinfo=timezone.utc)

        run_result = db.table("sync_runs").insert({
            "user_id": user_id,
            "sync_type": "initial_backfill",
            "status": "running",
            "started_at": now.isoformat(),
            "window_start": window_start.isoformat(),
            "window_end": now.isoformat(),
            "records_processed": 0,
        }).execute()
        run_id = run_result.data[0]["id"]

        try:
            client = GoogleFitnessClient(access_token)
            start_ms = int(window_start.timestamp() * 1000)
            end_ms = int(now.timestamp() * 1000)

            records = 0
            records += await SyncService._fetch_and_store_steps(db, client, user_id, start_ms, end_ms)
            records += await SyncService._fetch_and_store_heart_rate_daily(db, client, user_id, start_ms, end_ms)
            records += await SyncService._fetch_and_store_heart_rate_intraday(db, client, user_id, start_ms, end_ms)
            records += await SyncService._fetch_and_store_sleep_sessions(db, client, user_id, start_ms, end_ms)
            records += await SyncService._fetch_and_store_workout_sessions(db, client, user_id, start_ms, end_ms)
            records += await SyncService._fetch_and_store_weight(db, client, user_id, start_ms, end_ms)
            await SyncService._compute_rolling_averages(db, user_id)

            db.table("sync_runs").update({
                "status": "completed",
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "records_processed": records,
            }).eq("id", run_id).execute()

        except Exception as e:
            db.table("sync_runs").update({
                "status": "failed",
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "error_message": str(e)[:500],
            }).eq("id", run_id).execute()
            raise

    @staticmethod
    async def run_incremental(user_id: str) -> dict:
        """Run incremental sync for a user. Returns run info dict."""
        db = get_db()

        last_run = db.table("sync_runs").select("completed_at").eq("user_id", user_id).eq("status", "completed").order("completed_at", desc=True).limit(1).maybe_single().execute()

        now = datetime.now(timezone.utc)
        if last_run and last_run.data and last_run.data.get("completed_at"):
            last_sync = datetime.fromisoformat(last_run.data["completed_at"].replace("Z", "+00:00"))
            window_start = max(last_sync - timedelta(days=7), now - timedelta(days=30))
        else:
            window_start = now - timedelta(days=30)

        conn = db.table("oauth_connections").select("access_token_encrypted, refresh_token_encrypted, access_token_expires_at").eq("user_id", user_id).eq("provider", "google_health").eq("status", "active").maybe_single().execute()

        if not conn or not conn.data:
            raise ValueError(f"No active OAuth connection for user {user_id}")

        run_result = db.table("sync_runs").insert({
            "user_id": user_id,
            "sync_type": "scheduled_incremental",
            "status": "running",
            "started_at": now.isoformat(),
            "window_start": window_start.isoformat(),
            "window_end": now.isoformat(),
            "records_processed": 0,
        }).execute()
        run_id = run_result.data[0]["id"]

        try:
            try:
                access_token = await GoogleFitnessClient.refresh_access_token(conn.data["refresh_token_encrypted"])
            except TokenRefreshError as e:
                db.table("oauth_connections").update({"status": "error"}).eq("user_id", user_id).eq("provider", "google_health").execute()
                logger.error("Token refresh failed for user %s: %s", user_id, e.error_details)
                db.table("sync_runs").update({
                    "status": "failed",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "error_message": f"Token refresh failed: {str(e)[:500]}",
                }).eq("id", run_id).execute()
                asyncio.create_task(send_token_refresh_alert(
                    user_id=user_id,
                    error=e,
                    run_id=run_id,
                    sync_type="scheduled_incremental",
                    webhook_url=get_settings().alert_webhook_url,
                    timeout=get_settings().alert_webhook_timeout,
                ))
                raise

            db.table("oauth_connections").update({
                "access_token_encrypted": encrypt(access_token),
                "last_refresh_at": now.isoformat(),
            }).eq("user_id", user_id).eq("provider", "google_health").execute()
            client = GoogleFitnessClient(access_token)
            start_ms = int(window_start.timestamp() * 1000)
            end_ms = int(now.timestamp() * 1000)

            records = 0
            records += await SyncService._fetch_and_store_steps(db, client, user_id, start_ms, end_ms)
            records += await SyncService._fetch_and_store_heart_rate_daily(db, client, user_id, start_ms, end_ms)
            records += await SyncService._fetch_and_store_heart_rate_intraday(db, client, user_id, start_ms, end_ms)
            records += await SyncService._fetch_and_store_sleep_sessions(db, client, user_id, start_ms, end_ms)
            records += await SyncService._fetch_and_store_workout_sessions(db, client, user_id, start_ms, end_ms)
            records += await SyncService._fetch_and_store_weight(db, client, user_id, start_ms, end_ms)
            await SyncService._compute_rolling_averages(db, user_id)

            db.table("sync_runs").update({
                "status": "completed",
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "records_processed": records,
            }).eq("id", run_id).execute()

            return {"run_id": run_id, "status": "completed", "records_processed": records}

        except Exception as e:
            db.table("sync_runs").update({
                "status": "failed",
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "error_message": str(e)[:500],
            }).eq("id", run_id).execute()
            raise

    @staticmethod
    async def _fetch_and_store_steps(db, client: GoogleFitnessClient, user_id: str, start_ms: int, end_ms: int) -> int:
        """Fetch steps from Google, upsert raw events + daily metrics. Returns record count."""
        daily_steps = await client.get_steps_daily(start_ms, end_ms)
        records_upserted = 0

        for day in daily_steps:
            date_str = day["date"]
            steps = day["steps"]

            payload = {"date": date_str, "steps": steps}
            payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

            db.table("raw_health_events").upsert({
                "user_id": user_id,
                "source_system": "google_fitness",
                "data_type": "com.google.step_count.delta",
                "external_record_id": f"steps_daily_{date_str}",
                "start_time": f"{date_str}T00:00:00+00:00",
                "end_time": f"{date_str}T23:59:59+00:00",
                "payload_json": payload,
                "hash": payload_hash,
            }, on_conflict="user_id,data_type,external_record_id").execute()

            db.table("daily_metrics").upsert({
                "user_id": user_id,
                "metric_date": date_str,
                "steps_total": steps,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }, on_conflict="user_id,metric_date").execute()

            records_upserted += 1

        return records_upserted

    @staticmethod
    async def _fetch_and_store_heart_rate_daily(db, client: GoogleFitnessClient, user_id: str, start_ms: int, end_ms: int) -> int:
        """Fetch daily heart rate aggregates, upsert to raw_health_events + daily_metrics."""
        buckets = await client.get_heart_rate_daily(start_ms, end_ms)
        records_upserted = 0

        for bucket in buckets:
            start_ms_bucket = int(bucket["startTimeMillis"])
            dt = datetime.fromtimestamp(start_ms_bucket / 1000, tz=timezone.utc)
            date_str = dt.strftime("%Y-%m-%d")

            bpm_values = []
            for ds in bucket.get("dataset", []):
                for point in ds.get("point", []):
                    for val in point.get("value", []):
                        fp = val.get("fpVal")
                        if fp is not None and fp > 0:
                            bpm_values.append(fp)

            if not bpm_values:
                continue

            hr_avg = round(sum(bpm_values) / len(bpm_values), 1)
            hr_max = round(max(bpm_values), 1)
            # Resting HR approximated as the 10th percentile of daily readings
            sorted_vals = sorted(bpm_values)
            p10_idx = max(0, int(len(sorted_vals) * 0.10) - 1)
            hr_resting = round(sorted_vals[p10_idx], 1)

            payload = {"date": date_str, "hr_avg": hr_avg, "hr_max": hr_max, "hr_resting": hr_resting}
            payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

            db.table("raw_health_events").upsert({
                "user_id": user_id,
                "source_system": "google_fitness",
                "data_type": "com.google.heart_rate.bpm",
                "external_record_id": f"heart_rate_daily_{date_str}",
                "start_time": f"{date_str}T00:00:00+00:00",
                "end_time": f"{date_str}T23:59:59+00:00",
                "payload_json": payload,
                "hash": payload_hash,
            }, on_conflict="user_id,data_type,external_record_id").execute()

            db.table("daily_metrics").upsert({
                "user_id": user_id,
                "metric_date": date_str,
                "heart_rate_avg": hr_avg,
                "heart_rate_max": hr_max,
                "resting_heart_rate_avg": hr_resting,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }, on_conflict="user_id,metric_date").execute()

            records_upserted += 1

        return records_upserted

    @staticmethod
    async def _fetch_and_store_heart_rate_intraday(db, client: GoogleFitnessClient, user_id: str, start_ms: int, end_ms: int) -> int:
        """Fetch intraday heart rate points for each date in range, upsert to samples."""
        start_dt = datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc)
        end_dt = datetime.fromtimestamp(end_ms / 1000, tz=timezone.utc)
        records_upserted = 0

        current = start_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        while current <= end_dt:
            date_str = current.strftime("%Y-%m-%d")
            points = await client.get_heart_rate_intraday(date_str)

            for point in points:
                start_ns = int(point.get("startTimeNanos", 0))
                val_list = point.get("value", [])
                if not val_list:
                    current += timedelta(days=1)
                    continue
                bpm = val_list[0].get("fpVal")
                if bpm is None or bpm <= 0:
                    continue

                sample_time = datetime.fromtimestamp(start_ns / 1e9, tz=timezone.utc)
                source_id = f"hr_intraday_{start_ns}"

                db.table("samples").upsert({
                    "user_id": user_id,
                    "sample_type": "heart_rate",
                    "source_id": source_id,
                    "sample_time": sample_time.isoformat(),
                    "value_numeric": round(bpm, 1),
                    "unit": "bpm",
                    "metadata_json": {"raw_point": point},
                }, on_conflict="user_id,sample_type,source_id,sample_time").execute()

                records_upserted += 1

            current += timedelta(days=1)

        return records_upserted

    @staticmethod
    async def _fetch_and_store_sleep_sessions(db, client: GoogleFitnessClient, user_id: str, start_ms: int, end_ms: int) -> int:
        """Fetch sleep sessions, upsert to sessions + aggregate daily_metrics."""
        sessions = await client.get_sleep_sessions(start_ms, end_ms)
        records_upserted = 0
        daily_totals: dict[str, dict] = {}

        for session in sessions:
            session_id = session.get("id", str(uuid.uuid4()))
            start_time_ms = int(session.get("startTimeMillis", 0))
            end_time_ms = int(session.get("endTimeMillis", 0))

            if not start_time_ms or not end_time_ms:
                continue

            start_dt = datetime.fromtimestamp(start_time_ms / 1000, tz=timezone.utc)
            end_dt = datetime.fromtimestamp(end_time_ms / 1000, tz=timezone.utc)
            duration_minutes = round((end_time_ms - start_time_ms) / 60000, 1)
            # Credit sleep to the date it ends (morning wake-up date)
            metric_date = end_dt.strftime("%Y-%m-%d")

            payload = {"session_id": session_id, "start": start_dt.isoformat(), "end": end_dt.isoformat(), "duration_minutes": duration_minutes}
            payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

            db.table("raw_health_events").upsert({
                "user_id": user_id,
                "source_system": "google_fitness",
                "data_type": "com.google.sleep.segment",
                "external_record_id": session_id,
                "start_time": start_dt.isoformat(),
                "end_time": end_dt.isoformat(),
                "payload_json": payload,
                "hash": payload_hash,
            }, on_conflict="user_id,data_type,external_record_id").execute()

            db.table("sessions").upsert({
                "user_id": user_id,
                "session_type": "sleep",
                "source_id": session_id,
                "title": session.get("name", "Sleep"),
                "start_time": start_dt.isoformat(),
                "end_time": end_dt.isoformat(),
                "duration_minutes": duration_minutes,
                "summary_json": session,
            }, on_conflict="user_id,session_type,source_id").execute()

            if metric_date not in daily_totals:
                daily_totals[metric_date] = {"minutes": 0, "count": 0}
            daily_totals[metric_date]["minutes"] += duration_minutes
            daily_totals[metric_date]["count"] += 1
            records_upserted += 1

        for date_str, totals in daily_totals.items():
            db.table("daily_metrics").upsert({
                "user_id": user_id,
                "metric_date": date_str,
                "sleep_minutes_total": round(totals["minutes"], 1),
                "sleep_session_count": totals["count"],
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }, on_conflict="user_id,metric_date").execute()

        return records_upserted

    @staticmethod
    async def _fetch_and_store_workout_sessions(db, client: GoogleFitnessClient, user_id: str, start_ms: int, end_ms: int) -> int:
        """Fetch workout sessions, upsert to sessions + aggregate daily_metrics."""
        sessions = await client.get_workout_sessions(start_ms, end_ms)
        records_upserted = 0
        daily_totals: dict[str, dict] = {}

        for session in sessions:
            session_id = session.get("id", str(uuid.uuid4()))
            start_time_ms = int(session.get("startTimeMillis", 0))
            end_time_ms = int(session.get("endTimeMillis", 0))

            if not start_time_ms or not end_time_ms:
                continue

            start_dt = datetime.fromtimestamp(start_time_ms / 1000, tz=timezone.utc)
            end_dt = datetime.fromtimestamp(end_time_ms / 1000, tz=timezone.utc)
            duration_minutes = round((end_time_ms - start_time_ms) / 60000, 1)
            metric_date = start_dt.strftime("%Y-%m-%d")
            activity_type = session.get("activityType", 4)
            activity_name = ACTIVITY_TYPE_NAMES.get(activity_type, f"Activity {activity_type}")

            payload = {"session_id": session_id, "activity": activity_name, "start": start_dt.isoformat(), "end": end_dt.isoformat(), "duration_minutes": duration_minutes}
            payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

            db.table("raw_health_events").upsert({
                "user_id": user_id,
                "source_system": "google_fitness",
                "data_type": "com.google.activity.segment",
                "external_record_id": session_id,
                "start_time": start_dt.isoformat(),
                "end_time": end_dt.isoformat(),
                "payload_json": payload,
                "hash": payload_hash,
            }, on_conflict="user_id,data_type,external_record_id").execute()

            db.table("sessions").upsert({
                "user_id": user_id,
                "session_type": "workout",
                "source_id": session_id,
                "title": session.get("name") or activity_name,
                "start_time": start_dt.isoformat(),
                "end_time": end_dt.isoformat(),
                "duration_minutes": duration_minutes,
                "summary_json": {**session, "activity_name": activity_name},
            }, on_conflict="user_id,session_type,source_id").execute()

            if metric_date not in daily_totals:
                daily_totals[metric_date] = {"minutes": 0, "count": 0}
            daily_totals[metric_date]["minutes"] += duration_minutes
            daily_totals[metric_date]["count"] += 1
            records_upserted += 1

        for date_str, totals in daily_totals.items():
            db.table("daily_metrics").upsert({
                "user_id": user_id,
                "metric_date": date_str,
                "workout_minutes_total": round(totals["minutes"], 1),
                "workout_count": totals["count"],
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }, on_conflict="user_id,metric_date").execute()

        return records_upserted

    @staticmethod
    async def _fetch_and_store_weight(db, client: GoogleFitnessClient, user_id: str, start_ms: int, end_ms: int) -> int:
        """Fetch daily weight readings, upsert to raw_health_events + daily_metrics."""
        buckets = await client.get_weight(start_ms, end_ms)
        records_upserted = 0

        for bucket in buckets:
            start_ms_bucket = int(bucket["startTimeMillis"])
            dt = datetime.fromtimestamp(start_ms_bucket / 1000, tz=timezone.utc)
            date_str = dt.strftime("%Y-%m-%d")

            weight_kg = None
            for ds in bucket.get("dataset", []):
                for point in ds.get("point", []):
                    for val in point.get("value", []):
                        fp = val.get("fpVal")
                        if fp is not None and fp > 0:
                            weight_kg = round(fp, 2)
                            break

            if weight_kg is None:
                continue

            payload = {"date": date_str, "weight_kg": weight_kg}
            payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

            db.table("raw_health_events").upsert({
                "user_id": user_id,
                "source_system": "google_fitness",
                "data_type": "com.google.weight",
                "external_record_id": f"weight_{date_str}",
                "start_time": f"{date_str}T00:00:00+00:00",
                "end_time": f"{date_str}T23:59:59+00:00",
                "payload_json": payload,
                "hash": payload_hash,
            }, on_conflict="user_id,data_type,external_record_id").execute()

            db.table("daily_metrics").upsert({
                "user_id": user_id,
                "metric_date": date_str,
                "weight_latest": weight_kg,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }, on_conflict="user_id,metric_date").execute()

            records_upserted += 1

        return records_upserted

    @staticmethod
    async def _compute_rolling_averages(db, user_id: str) -> None:
        """Recompute 7-day rolling averages for steps, sleep, and weight across all dates."""
        result = db.table("daily_metrics").select(
            "metric_date,steps_total,sleep_minutes_total,weight_latest"
        ).eq("user_id", user_id).order("metric_date").execute()

        rows = result.data or []
        if not rows:
            return

        for i, row in enumerate(rows):
            window = rows[max(0, i - 6): i + 1]

            steps_vals = [r["steps_total"] for r in window if r.get("steps_total") is not None]
            sleep_vals = [r["sleep_minutes_total"] for r in window if r.get("sleep_minutes_total") is not None]
            weight_vals = [r["weight_latest"] for r in window if r.get("weight_latest") is not None]

            update = {"updated_at": datetime.now(timezone.utc).isoformat()}
            if steps_vals:
                update["steps_7d_avg"] = round(sum(steps_vals) / len(steps_vals), 1)
            if sleep_vals:
                update["sleep_7d_avg"] = round(sum(sleep_vals) / len(sleep_vals), 1)
            if weight_vals:
                update["weight_7d_avg"] = round(sum(weight_vals) / len(weight_vals), 2)

            if len(update) > 1:
                db.table("daily_metrics").update(update).eq("user_id", user_id).eq("metric_date", row["metric_date"]).execute()

    @staticmethod
    async def run_reconcile_all_users() -> dict:
        """
        Nightly reconcile sweep: re-fetch the last 30 days for every active user.
        Returns a summary dict with per-user results.
        """
        db = get_db()
        users = await SyncService.get_all_active_users(db)
        results = {"total": len(users), "completed": 0, "failed": 0, "skipped": 0, "details": []}

        for user_row in users:
            user_id = user_row["id"]
            conn = (
                db.table("oauth_connections")
                .select("refresh_token_encrypted")
                .eq("user_id", user_id)
                .eq("provider", "google_health")
                .eq("status", "active")
                .maybe_single()
                .execute()
            )
            if not conn or not conn.data:
                results["skipped"] += 1
                results["details"].append({"user_id": user_id, "status": "skipped", "reason": "no_active_connection"})
                continue

            now = datetime.now(timezone.utc)
            window_start = now - timedelta(days=30)

            run_result = db.table("sync_runs").insert({
                "user_id": user_id,
                "sync_type": "reconcile",
                "status": "running",
                "started_at": now.isoformat(),
                "window_start": window_start.isoformat(),
                "window_end": now.isoformat(),
                "records_processed": 0,
            }).execute()
            run_id = run_result.data[0]["id"]

            try:
                try:
                    access_token = await GoogleFitnessClient.refresh_access_token(
                        conn.data["refresh_token_encrypted"]
                    )
                except TokenRefreshError as e:
                    db.table("oauth_connections").update({"status": "error"}).eq("user_id", user_id).eq("provider", "google_health").execute()
                    logger.error("Token refresh failed for user %s: %s", user_id, e.error_details)
                    db.table("sync_runs").update({
                        "status": "failed",
                        "completed_at": datetime.now(timezone.utc).isoformat(),
                        "error_message": f"Token refresh failed: {str(e)[:500]}",
                    }).eq("id", run_id).execute()
                    asyncio.create_task(send_token_refresh_alert(
                        user_id=user_id,
                        error=e,
                        run_id=run_id,
                        sync_type="nightly_reconcile",
                        webhook_url=get_settings().alert_webhook_url,
                        timeout=get_settings().alert_webhook_timeout,
                    ))
                    raise

                db.table("oauth_connections").update({
                    "access_token_encrypted": encrypt(access_token),
                    "last_refresh_at": now.isoformat(),
                }).eq("user_id", user_id).eq("provider", "google_health").execute()

                client = GoogleFitnessClient(access_token)
                start_ms = int(window_start.timestamp() * 1000)
                end_ms = int(now.timestamp() * 1000)

                records = 0
                records += await SyncService._fetch_and_store_steps(db, client, user_id, start_ms, end_ms)
                records += await SyncService._fetch_and_store_heart_rate_daily(db, client, user_id, start_ms, end_ms)
                records += await SyncService._fetch_and_store_heart_rate_intraday(db, client, user_id, start_ms, end_ms)
                records += await SyncService._fetch_and_store_sleep_sessions(db, client, user_id, start_ms, end_ms)
                records += await SyncService._fetch_and_store_workout_sessions(db, client, user_id, start_ms, end_ms)
                records += await SyncService._fetch_and_store_weight(db, client, user_id, start_ms, end_ms)
                await SyncService._compute_rolling_averages(db, user_id)

                db.table("sync_runs").update({
                    "status": "completed",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "records_processed": records,
                }).eq("id", run_id).execute()

                results["completed"] += 1
                results["details"].append({"user_id": user_id, "status": "completed", "records_processed": records})

            except Exception as exc:
                db.table("sync_runs").update({
                    "status": "failed",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "error_message": str(exc)[:500],
                }).eq("id", run_id).execute()
                results["failed"] += 1
                results["details"].append({"user_id": user_id, "status": "failed", "error": str(exc)[:200]})

        return results

    @staticmethod
    async def get_all_active_users(db) -> list:
        result = db.table("users").select("id").eq("is_active", True).execute()
        return result.data or []
