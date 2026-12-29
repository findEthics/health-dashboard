import asyncio
import hashlib
import json
import logging
import uuid
from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.api.deps import get_db
from app.config import get_settings
from app.services.alerting import send_token_refresh_alert
from app.services.encryption import decrypt, encrypt
from app.services.exceptions import TokenRefreshError
from app.services.google_fitness_client import (
    GoogleHealthClient,
    RefreshedToken,
    _format_http_error,
)

logger = logging.getLogger(__name__)


def _iter_date_chunks(
    start_date: date, end_date: date, chunk_days: int = 30
) -> Iterator[tuple[str, str]]:
    """Yield inclusive (YYYY-MM-DD, YYYY-MM-DD) slices of at most `chunk_days` days."""
    cur = start_date
    while cur <= end_date:
        chunk_end = min(end_date, cur + timedelta(days=chunk_days - 1))
        yield cur.isoformat(), chunk_end.isoformat()
        cur = chunk_end + timedelta(days=1)


class SyncService:
    @staticmethod
    async def run_initial_backfill_task(user_id: str, access_token: str) -> None:
        """Background task: full historical backfill for all synced domains."""
        db = get_db()
        now = datetime.now(timezone.utc)
        window_start = datetime(2015, 1, 1, tzinfo=timezone.utc)

        run_result = (
            db.table("sync_runs")
            .insert(
                {
                    "user_id": user_id,
                    "sync_type": "initial_backfill",
                    "status": "running",
                    "started_at": now.isoformat(),
                    "window_start": window_start.isoformat(),
                    "window_end": now.isoformat(),
                    "records_processed": 0,
                }
            )
            .execute()
        )
        run_id = run_result.data[0]["id"]

        try:
            client = GoogleHealthClient(access_token)
            start_date = window_start.strftime("%Y-%m-%d")
            end_date = now.strftime("%Y-%m-%d")

            records = 0
            domain_results: dict = {}
            for _fetcher, _name in [
                (SyncService._fetch_and_store_steps, "steps"),
                (SyncService._fetch_and_store_heart_rate_daily, "heart_rate_daily"),
                (SyncService._fetch_and_store_heart_rate_intraday, "heart_rate_intraday"),
                (SyncService._fetch_and_store_sleep_sessions, "sleep"),
                (SyncService._fetch_and_store_workout_sessions, "workouts"),
                (SyncService._fetch_and_store_weight, "weight"),
                (SyncService._fetch_and_store_body_fat, "body_fat"),
            ]:
                try:
                    n = await _fetcher(db, client, user_id, start_date, end_date)
                    logger.info(
                        "Backfill fetcher %s: %d records (%s to %s)", _name, n, start_date, end_date
                    )
                    records += n
                    domain_results[_name] = {
                        "status": "success",
                        "records_processed": n,
                        "error": None,
                    }
                except Exception as _e:
                    logger.error("Non-fatal backfill error for %s: %s", _name, _e, exc_info=True)
                    domain_results[_name] = {
                        "status": "failed",
                        "records_processed": 0,
                        "error": str(_e)[:200],
                    }
            await SyncService._compute_rolling_averages(db, user_id)

            domains_failed = sum(1 for d in domain_results.values() if d["status"] == "failed")
            total_domains = len(domain_results)
            if domains_failed == 0:
                final_status = "completed"
            elif domains_failed == total_domains:
                final_status = "failed"
            else:
                final_status = "partial"

            db.table("sync_runs").update(
                {
                    "status": final_status,
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "records_processed": records,
                    "details_json": {
                        "domain_results": domain_results,
                        "total_domains": total_domains,
                        "domains_succeeded": total_domains - domains_failed,
                        "domains_failed": domains_failed,
                    },
                }
            ).eq("id", run_id).execute()

        except Exception as e:
            db.table("sync_runs").update(
                {
                    "status": "failed",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "error_message": str(e)[:500],
                }
            ).eq("id", run_id).execute()
            raise

    @staticmethod
    async def _get_valid_access_token(
        db,
        user_id: str,
        conn_row: dict[str, Any],
        *,
        force_refresh: bool = False,
    ) -> str:
        """Return a valid Google access token, reusing a cached token (>5m buffer) when possible."""
        now = datetime.now(timezone.utc)
        if not force_refresh:
            enc_access = conn_row.get("access_token_encrypted")
            exp_raw = conn_row.get("access_token_expires_at")
            if enc_access and exp_raw:
                try:
                    exp_dt = (
                        exp_raw
                        if isinstance(exp_raw, datetime)
                        else datetime.fromisoformat(str(exp_raw).replace("Z", "+00:00"))
                    )
                    if exp_dt.tzinfo is None:
                        exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                    if exp_dt > now + timedelta(minutes=5):
                        token = decrypt(enc_access)
                        if token:
                            return token
                except Exception:
                    pass

        if getattr(GoogleHealthClient.refresh_access_token, "_is_unpatched_default", False) is True:
            refreshed = await GoogleHealthClient.refresh_access_token_details(
                conn_row["refresh_token_encrypted"]
            )
        else:
            tok = await GoogleHealthClient.refresh_access_token(conn_row["refresh_token_encrypted"])
            refreshed = RefreshedToken(access_token=tok, expires_in=None, refresh_token=None)

        enc_new_access = encrypt(refreshed.access_token)
        update_payload: dict[str, Any] = {
            "access_token_encrypted": enc_new_access,
            "last_refresh_at": now.isoformat(),
        }
        conn_row["access_token_encrypted"] = enc_new_access
        if refreshed.expires_in is not None:
            new_exp = (now + timedelta(seconds=refreshed.expires_in)).isoformat()
            update_payload["access_token_expires_at"] = new_exp
            conn_row["access_token_expires_at"] = new_exp
        if refreshed.refresh_token:
            enc_new_refresh = encrypt(refreshed.refresh_token)
            update_payload["refresh_token_encrypted"] = enc_new_refresh
            conn_row["refresh_token_encrypted"] = enc_new_refresh

        db.table("oauth_connections").update(update_payload).eq("user_id", user_id).eq(
            "provider", "google_health"
        ).execute()
        return refreshed.access_token

    @staticmethod
    async def run_incremental(user_id: str, lookback_days: int | None = None) -> dict:
        """Run incremental sync for a user. Returns run info dict."""
        db = get_db()

        now = datetime.now(timezone.utc)
        if lookback_days is not None:
            if lookback_days < 1 or lookback_days > 180:
                raise ValueError("lookback_days must be between 1 and 180")
            window_start = now - timedelta(days=lookback_days)
        else:
            last_run = (
                db.table("sync_runs")
                .select("completed_at")
                .eq("user_id", user_id)
                .eq("status", "completed")
                .order("completed_at", desc=True)
                .limit(1)
                .maybe_single()
                .execute()
            )
            if last_run and last_run.data and last_run.data.get("completed_at"):
                last_sync = datetime.fromisoformat(
                    last_run.data["completed_at"].replace("Z", "+00:00")
                )
                window_start = max(last_sync - timedelta(days=7), now - timedelta(days=180))
            else:
                window_start = now - timedelta(days=29)

        conn = (
            db.table("oauth_connections")
            .select(
                "access_token_encrypted, refresh_token_encrypted, access_token_expires_at, scopes_granted"
            )
            .eq("user_id", user_id)
            .eq("provider", "google_health")
            .eq("status", "active")
            .maybe_single()
            .execute()
        )

        if not conn or not conn.data:
            raise ValueError(f"No active OAuth connection for user {user_id}")

        run_result = (
            db.table("sync_runs")
            .insert(
                {
                    "user_id": user_id,
                    "sync_type": "scheduled_incremental",
                    "status": "running",
                    "started_at": now.isoformat(),
                    "window_start": window_start.isoformat(),
                    "window_end": now.isoformat(),
                    "records_processed": 0,
                }
            )
            .execute()
        )
        run_id = run_result.data[0]["id"]

        scopes_granted = conn.data.get("scopes_granted", [])
        if not any("googlehealth.activity_and_fitness.readonly" in s for s in scopes_granted):
            db.table("sync_runs").update(
                {
                    "status": "failed",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "error_message": "Missing Google Health scopes. Please disconnect and reconnect your Google account.",
                }
            ).eq("id", run_id).execute()
            raise ValueError("Missing Google Health scopes — re-auth required")

        try:
            try:
                access_token = await SyncService._get_valid_access_token(db, user_id, conn.data)
                client = GoogleHealthClient(
                    access_token,
                    refresh_callback=lambda: SyncService._get_valid_access_token(
                        db, user_id, conn.data, force_refresh=True
                    ),
                )
                start_date = window_start.strftime("%Y-%m-%d")
                end_date = now.strftime("%Y-%m-%d")
                date_chunks = list(
                    _iter_date_chunks(window_start.date(), now.date(), chunk_days=30)
                )

                records = 0
                domain_results: dict = {}
                for _fetcher, _name in [
                    (SyncService._fetch_and_store_steps, "steps"),
                    (SyncService._fetch_and_store_heart_rate_daily, "heart_rate_daily"),
                    (SyncService._fetch_and_store_sleep_sessions, "sleep"),
                    (SyncService._fetch_and_store_workout_sessions, "workouts"),
                    (SyncService._fetch_and_store_weight, "weight"),
                    (SyncService._fetch_and_store_body_fat, "body_fat"),
                ]:
                    try:
                        domain_records = 0
                        for chunk_start, chunk_end in date_chunks:
                            domain_records += await _fetcher(
                                db, client, user_id, chunk_start, chunk_end
                            )
                        logger.info(
                            "Incremental fetcher %s: %d records (%s to %s)",
                            _name,
                            domain_records,
                            start_date,
                            end_date,
                        )
                        records += domain_records
                        domain_results[_name] = {
                            "status": "success",
                            "records_processed": domain_records,
                            "error": None,
                        }
                    except TokenRefreshError:
                        raise
                    except Exception as _e:
                        err_summary = _format_http_error(_e)
                        logger.error(
                            "Non-fatal incremental error for %s: %s",
                            _name,
                            err_summary,
                            exc_info=True,
                        )
                        domain_results[_name] = {
                            "status": "failed",
                            "records_processed": 0,
                            "error": err_summary,
                        }
            except TokenRefreshError as e:
                db.table("oauth_connections").update({"status": "error"}).eq("user_id", user_id).eq(
                    "provider", "google_health"
                ).execute()
                logger.error("Token refresh failed for user %s: %s", user_id, e.error_details)
                db.table("sync_runs").update(
                    {
                        "status": "failed",
                        "completed_at": datetime.now(timezone.utc).isoformat(),
                        "error_message": f"Token refresh failed: {str(e)[:500]}",
                    }
                ).eq("id", run_id).execute()
                asyncio.create_task(
                    send_token_refresh_alert(
                        user_id=user_id,
                        error=e,
                        run_id=run_id,
                        sync_type="scheduled_incremental",
                        webhook_url=get_settings().alert_webhook_url,
                        timeout=get_settings().alert_webhook_timeout,
                    )
                )
                raise

            await SyncService._compute_rolling_averages(db, user_id)

            domains_failed = sum(1 for d in domain_results.values() if d["status"] == "failed")
            total_domains = len(domain_results)
            if domains_failed == 0:
                final_status = "completed"
            elif domains_failed == total_domains:
                final_status = "failed"
            else:
                final_status = "partial"

            error_summary = (
                "; ".join(
                    f"{k}: {v['error']}" for k, v in domain_results.items() if v.get("error")
                )[:500]
                if domains_failed > 0
                else None
            )

            update_payload: dict[str, Any] = {
                "status": final_status,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "records_processed": records,
                "details_json": {
                    "domain_results": domain_results,
                    "total_domains": total_domains,
                    "domains_succeeded": total_domains - domains_failed,
                    "domains_failed": domains_failed,
                },
            }
            if error_summary:
                update_payload["error_message"] = error_summary

            db.table("sync_runs").update(update_payload).eq("id", run_id).execute()

            return {"run_id": run_id, "status": final_status, "records_processed": records}

        except Exception as e:
            db.table("sync_runs").update(
                {
                    "status": "failed",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "error_message": _format_http_error(e)[:500],
                }
            ).eq("id", run_id).execute()
            raise

    @staticmethod
    async def _fetch_and_store_steps(
        db, client: GoogleHealthClient, user_id: str, start_date: str, end_date: str
    ) -> int:
        """Fetch steps from Google, upsert raw events + daily metrics. Returns record count."""
        daily_steps = await client.get_steps_daily(start_date, end_date)
        records_upserted = 0

        for day in daily_steps:
            date_str = day["date"]
            steps = day["steps"]

            payload = {"date": date_str, "steps": steps}
            payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

            db.table("raw_health_events").upsert(
                {
                    "user_id": user_id,
                    "source_system": "google_health",
                    "data_type": "com.google.step_count.delta",
                    "external_record_id": f"steps_daily_{date_str}",
                    "start_time": f"{date_str}T00:00:00+00:00",
                    "end_time": f"{date_str}T23:59:59+00:00",
                    "payload_json": payload,
                    "hash": payload_hash,
                },
                on_conflict="user_id,data_type,external_record_id",
            ).execute()

            db.table("daily_metrics").upsert(
                {
                    "user_id": user_id,
                    "metric_date": date_str,
                    "steps_total": steps,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                },
                on_conflict="user_id,metric_date",
            ).execute()

            records_upserted += 1

        return records_upserted

    @staticmethod
    async def _fetch_and_store_heart_rate_daily(
        db, client: GoogleHealthClient, user_id: str, start_date: str, end_date: str
    ) -> int:
        """Fetch daily heart rate aggregates, upsert to raw_health_events + daily_metrics."""
        buckets = await client.get_heart_rate_daily(start_date, end_date)
        records_upserted = 0

        for day in buckets:
            date_str = day["date"]
            hr_avg = day.get("hr_avg", 0.0)
            hr_max = day.get("hr_max", 0.0)
            hr_resting = day.get("hr_resting", 0.0)

            if not hr_avg and not hr_resting:
                continue

            payload = {
                "date": date_str,
                "hr_avg": hr_avg,
                "hr_max": hr_max,
                "hr_resting": hr_resting,
            }
            payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

            db.table("raw_health_events").upsert(
                {
                    "user_id": user_id,
                    "source_system": "google_health",
                    "data_type": "heart_rate_daily",
                    "external_record_id": f"heart_rate_daily_{date_str}",
                    "start_time": f"{date_str}T00:00:00+00:00",
                    "end_time": f"{date_str}T23:59:59+00:00",
                    "payload_json": payload,
                    "hash": payload_hash,
                },
                on_conflict="user_id,data_type,external_record_id",
            ).execute()

            db.table("daily_metrics").upsert(
                {
                    "user_id": user_id,
                    "metric_date": date_str,
                    "heart_rate_avg": hr_avg,
                    "heart_rate_max": hr_max,
                    "resting_heart_rate_avg": hr_resting,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                },
                on_conflict="user_id,metric_date",
            ).execute()

            records_upserted += 1

        return records_upserted

    @staticmethod
    async def _fetch_and_store_heart_rate_intraday(
        db, client: GoogleHealthClient, user_id: str, start_date: str, end_date: str
    ) -> int:
        """Fetch intraday heart rate points for the date range in one pass, upsert to samples."""
        points = await client.get_heart_rate_intraday(start_date, end_date)
        records_upserted = 0

        for point in points:
            hr = point.get("heartRate", {})
            bpm = hr.get("beatsPerMinute")
            raw_ts = hr.get("sampleTime", "")
            sample_time_str = raw_ts.get("physicalTime", "") if isinstance(raw_ts, dict) else raw_ts
            if bpm is None or float(bpm) <= 0 or not sample_time_str:
                continue

            source_id = f"hr_intraday_{sample_time_str}"
            db.table("samples").upsert(
                {
                    "user_id": user_id,
                    "sample_type": "heart_rate",
                    "source_id": source_id,
                    "sample_time": sample_time_str,
                    "value_numeric": round(float(bpm), 1),
                    "unit": "bpm",
                    "metadata_json": {"raw_point": point},
                },
                on_conflict="user_id,sample_type,source_id,sample_time",
            ).execute()

            records_upserted += 1

        return records_upserted

    @staticmethod
    async def _fetch_and_store_sleep_sessions(
        db, client: GoogleHealthClient, user_id: str, start_date: str, end_date: str
    ) -> int:
        """Fetch sleep sessions, upsert to sessions + aggregate daily_metrics."""
        sessions = await client.get_sleep_sessions(start_date, end_date)
        records_upserted = 0
        daily_totals: dict[str, dict] = {}

        for session in sessions:
            session_id = session.get("id") or str(uuid.uuid4())
            start_time_str = session.get("startTime", "")
            end_time_str = session.get("endTime", "")

            if not start_time_str or not end_time_str:
                continue

            duration_minutes = round(float(session.get("duration_minutes", 0)), 1)
            end_dt = datetime.fromisoformat(end_time_str.replace("Z", "+00:00"))
            metric_date = end_dt.strftime("%Y-%m-%d")

            payload = {
                "session_id": session_id,
                "start": start_time_str,
                "end": end_time_str,
                "duration_minutes": duration_minutes,
            }
            payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

            db.table("raw_health_events").upsert(
                {
                    "user_id": user_id,
                    "source_system": "google_health",
                    "data_type": "sleep_session",
                    "external_record_id": session_id,
                    "start_time": start_time_str,
                    "end_time": end_time_str,
                    "payload_json": payload,
                    "hash": payload_hash,
                },
                on_conflict="user_id,data_type,external_record_id",
            ).execute()

            db.table("sessions").upsert(
                {
                    "user_id": user_id,
                    "session_type": "sleep",
                    "source_id": session_id,
                    "title": session.get("name", "Sleep"),
                    "start_time": start_time_str,
                    "end_time": end_time_str,
                    "duration_minutes": duration_minutes,
                    "summary_json": session,
                },
                on_conflict="user_id,session_type,source_id",
            ).execute()

            if metric_date not in daily_totals:
                daily_totals[metric_date] = {"minutes": 0, "count": 0}
            daily_totals[metric_date]["minutes"] += duration_minutes
            daily_totals[metric_date]["count"] += 1
            records_upserted += 1

        for date_str, totals in daily_totals.items():
            db.table("daily_metrics").upsert(
                {
                    "user_id": user_id,
                    "metric_date": date_str,
                    "sleep_minutes_total": round(totals["minutes"], 1),
                    "sleep_session_count": totals["count"],
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                },
                on_conflict="user_id,metric_date",
            ).execute()

        return records_upserted

    @staticmethod
    async def _fetch_and_store_workout_sessions(
        db, client: GoogleHealthClient, user_id: str, start_date: str, end_date: str
    ) -> int:
        """Fetch workout sessions, upsert to sessions + aggregate daily_metrics."""
        sessions = await client.get_workout_sessions(start_date, end_date)
        records_upserted = 0
        daily_totals: dict[str, dict] = {}

        for session in sessions:
            session_id = session.get("id") or str(uuid.uuid4())
            start_time_str = session.get("startTime", "")
            end_time_str = session.get("endTime", "")

            if not start_time_str or not end_time_str:
                continue

            duration_minutes = round(float(session.get("duration_minutes", 0)), 1)
            start_dt = datetime.fromisoformat(start_time_str.replace("Z", "+00:00"))
            metric_date = start_dt.strftime("%Y-%m-%d")
            activity_type_raw = session.get("activityType", 4)
            try:
                activity_type = int(activity_type_raw)
            except (ValueError, TypeError):
                activity_type = 4  # Unknown
            activity_name = session.get("name", f"Activity {activity_type}")

            payload = {
                "session_id": session_id,
                "activity": activity_name,
                "start": start_time_str,
                "end": end_time_str,
                "duration_minutes": duration_minutes,
            }
            payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

            db.table("raw_health_events").upsert(
                {
                    "user_id": user_id,
                    "source_system": "google_health",
                    "data_type": "workout_session",
                    "external_record_id": session_id,
                    "start_time": start_time_str,
                    "end_time": end_time_str,
                    "payload_json": payload,
                    "hash": payload_hash,
                },
                on_conflict="user_id,data_type,external_record_id",
            ).execute()

            db.table("sessions").upsert(
                {
                    "user_id": user_id,
                    "session_type": "workout",
                    "source_id": session_id,
                    "title": activity_name,
                    "start_time": start_time_str,
                    "end_time": end_time_str,
                    "duration_minutes": duration_minutes,
                    "summary_json": session,
                },
                on_conflict="user_id,session_type,source_id",
            ).execute()

            if metric_date not in daily_totals:
                daily_totals[metric_date] = {"minutes": 0, "count": 0}
            daily_totals[metric_date]["minutes"] += duration_minutes
            daily_totals[metric_date]["count"] += 1
            records_upserted += 1

        for date_str, totals in daily_totals.items():
            db.table("daily_metrics").upsert(
                {
                    "user_id": user_id,
                    "metric_date": date_str,
                    "workout_minutes_total": round(totals["minutes"], 1),
                    "workout_count": totals["count"],
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                },
                on_conflict="user_id,metric_date",
            ).execute()

        return records_upserted

    @staticmethod
    async def _fetch_and_store_weight(
        db, client: GoogleHealthClient, user_id: str, start_date: str, end_date: str
    ) -> int:
        """Fetch daily weight readings, upsert to raw_health_events + daily_metrics."""
        readings = await client.get_weight(start_date, end_date)
        records_upserted = 0

        for reading in readings:
            date_str = reading.get("date", "")
            weight_kg = reading.get("weight_kg")

            if not date_str or weight_kg is None or weight_kg <= 0:
                continue

            weight_kg = round(float(weight_kg), 2)
            payload = {"date": date_str, "weight_kg": weight_kg}
            payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

            db.table("raw_health_events").upsert(
                {
                    "user_id": user_id,
                    "source_system": "google_health",
                    "data_type": "weight",
                    "external_record_id": f"weight_{date_str}",
                    "start_time": f"{date_str}T00:00:00+00:00",
                    "end_time": f"{date_str}T23:59:59+00:00",
                    "payload_json": payload,
                    "hash": payload_hash,
                },
                on_conflict="user_id,data_type,external_record_id",
            ).execute()

            db.table("daily_metrics").upsert(
                {
                    "user_id": user_id,
                    "metric_date": date_str,
                    "weight_latest": weight_kg,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                },
                on_conflict="user_id,metric_date",
            ).execute()

            records_upserted += 1

        return records_upserted

    @staticmethod
    async def _fetch_and_store_body_fat(
        db, client: GoogleHealthClient, user_id: str, start_date: str, end_date: str
    ) -> int:
        """Fetch body fat % readings, upsert to raw_health_events + daily_metrics."""
        readings = await client.get_body_fat(start_date, end_date)
        records_upserted = 0

        for reading in readings:
            date_str = reading.get("date", "")
            body_fat_pct = reading.get("body_fat_pct")

            if not date_str or body_fat_pct is None or body_fat_pct <= 0:
                continue

            payload = {"date": date_str, "body_fat_pct": body_fat_pct}
            payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

            db.table("raw_health_events").upsert(
                {
                    "user_id": user_id,
                    "source_system": "google_health",
                    "data_type": "body_fat",
                    "external_record_id": f"body_fat_{date_str}",
                    "start_time": f"{date_str}T00:00:00+00:00",
                    "end_time": f"{date_str}T23:59:59+00:00",
                    "payload_json": payload,
                    "hash": payload_hash,
                },
                on_conflict="user_id,data_type,external_record_id",
            ).execute()

            db.table("daily_metrics").upsert(
                {
                    "user_id": user_id,
                    "metric_date": date_str,
                    "body_fat_pct": body_fat_pct,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                },
                on_conflict="user_id,metric_date",
            ).execute()

            records_upserted += 1

        return records_upserted

    @staticmethod
    async def _compute_rolling_averages(db, user_id: str) -> None:
        """Recompute 7-day rolling averages for steps, sleep, weight, and body fat across all dates."""
        result = (
            db.table("daily_metrics")
            .select("metric_date,steps_total,sleep_minutes_total,weight_latest,body_fat_pct")
            .eq("user_id", user_id)
            .order("metric_date")
            .execute()
        )

        rows = result.data or []
        if not rows:
            return

        for i, row in enumerate(rows):
            window = rows[max(0, i - 6) : i + 1]

            steps_vals = [r["steps_total"] for r in window if r.get("steps_total") is not None]
            sleep_vals = [
                r["sleep_minutes_total"] for r in window if r.get("sleep_minutes_total") is not None
            ]
            weight_vals = [r["weight_latest"] for r in window if r.get("weight_latest") is not None]
            bf_vals = [r["body_fat_pct"] for r in window if r.get("body_fat_pct") is not None]

            update = {"updated_at": datetime.now(timezone.utc).isoformat()}
            if steps_vals:
                update["steps_7d_avg"] = round(sum(steps_vals) / len(steps_vals), 1)
            if sleep_vals:
                update["sleep_7d_avg"] = round(sum(sleep_vals) / len(sleep_vals), 1)
            if weight_vals:
                update["weight_7d_avg"] = round(sum(weight_vals) / len(weight_vals), 2)
            if bf_vals:
                update["body_fat_7d_avg"] = round(sum(bf_vals) / len(bf_vals), 2)

            if len(update) > 1:
                db.table("daily_metrics").update(update).eq("user_id", user_id).eq(
                    "metric_date", row["metric_date"]
                ).execute()

    @staticmethod
    async def run_reconcile_for_user(user_id: str, db=None) -> dict:
        """Re-fetch the last 30 days for a single active user."""
        db = db or get_db()
        conn = (
            db.table("oauth_connections")
            .select("access_token_encrypted, refresh_token_encrypted, access_token_expires_at")
            .eq("user_id", user_id)
            .eq("provider", "google_health")
            .eq("status", "active")
            .maybe_single()
            .execute()
        )
        if not conn or not conn.data:
            return {"user_id": user_id, "status": "skipped", "reason": "no_active_connection"}

        now = datetime.now(timezone.utc)
        window_start = now - timedelta(days=30)

        run_result = (
            db.table("sync_runs")
            .insert(
                {
                    "user_id": user_id,
                    "sync_type": "reconcile",
                    "status": "running",
                    "started_at": now.isoformat(),
                    "window_start": window_start.isoformat(),
                    "window_end": now.isoformat(),
                    "records_processed": 0,
                }
            )
            .execute()
        )
        run_id = run_result.data[0]["id"]

        try:
            try:
                access_token = await SyncService._get_valid_access_token(db, user_id, conn.data)
                client = GoogleHealthClient(
                    access_token,
                    refresh_callback=lambda: SyncService._get_valid_access_token(
                        db, user_id, conn.data, force_refresh=True
                    ),
                )
                start_date = window_start.strftime("%Y-%m-%d")
                end_date = now.strftime("%Y-%m-%d")

                records = 0
                domain_results: dict = {}
                for _fetcher, _name in [
                    (SyncService._fetch_and_store_steps, "steps"),
                    (SyncService._fetch_and_store_heart_rate_daily, "heart_rate_daily"),
                    (SyncService._fetch_and_store_sleep_sessions, "sleep"),
                    (SyncService._fetch_and_store_workout_sessions, "workouts"),
                    (SyncService._fetch_and_store_weight, "weight"),
                    (SyncService._fetch_and_store_body_fat, "body_fat"),
                ]:
                    try:
                        n = await _fetcher(db, client, user_id, start_date, end_date)
                        logger.info(
                            "Reconcile fetcher %s: %d records (%s to %s)",
                            _name,
                            n,
                            start_date,
                            end_date,
                        )
                        records += n
                        domain_results[_name] = {
                            "status": "success",
                            "records_processed": n,
                            "error": None,
                        }
                    except TokenRefreshError:
                        raise
                    except Exception as _e:
                        err_summary = _format_http_error(_e)
                        logger.error(
                            "Non-fatal reconcile error for %s user=%s: %s",
                            _name,
                            user_id,
                            err_summary,
                            exc_info=True,
                        )
                        domain_results[_name] = {
                            "status": "failed",
                            "records_processed": 0,
                            "error": err_summary,
                        }
            except TokenRefreshError as e:
                db.table("oauth_connections").update({"status": "error"}).eq("user_id", user_id).eq(
                    "provider", "google_health"
                ).execute()
                logger.error("Token refresh failed for user %s: %s", user_id, e.error_details)
                db.table("sync_runs").update(
                    {
                        "status": "failed",
                        "completed_at": datetime.now(timezone.utc).isoformat(),
                        "error_message": f"Token refresh failed: {str(e)[:500]}",
                    }
                ).eq("id", run_id).execute()
                asyncio.create_task(
                    send_token_refresh_alert(
                        user_id=user_id,
                        error=e,
                        run_id=run_id,
                        sync_type="nightly_reconcile",
                        webhook_url=get_settings().alert_webhook_url,
                        timeout=get_settings().alert_webhook_timeout,
                    )
                )
                raise

            await SyncService._compute_rolling_averages(db, user_id)

            domains_failed = sum(1 for d in domain_results.values() if d["status"] == "failed")
            total_domains = len(domain_results)
            if domains_failed == 0:
                final_status = "completed"
            elif domains_failed == total_domains:
                final_status = "failed"
            else:
                final_status = "partial"

            db.table("sync_runs").update(
                {
                    "status": final_status,
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "records_processed": records,
                    "details_json": {
                        "domain_results": domain_results,
                        "total_domains": total_domains,
                        "domains_succeeded": total_domains - domains_failed,
                        "domains_failed": domains_failed,
                    },
                }
            ).eq("id", run_id).execute()

            return {
                "user_id": user_id,
                "run_id": run_id,
                "status": final_status,
                "records_processed": records,
            }

        except Exception as exc:
            db.table("sync_runs").update(
                {
                    "status": "failed",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "error_message": _format_http_error(exc)[:500],
                }
            ).eq("id", run_id).execute()
            raise

    @staticmethod
    async def run_reconcile_all_users() -> dict:
        """
        Nightly reconcile sweep: re-fetch the last 30 days for every active user.
        Returns a summary dict with per-user results.
        """
        db = get_db()
        users = await SyncService.get_all_active_users(db)
        results: dict[str, Any] = {
            "total": len(users),
            "completed": 0,
            "failed": 0,
            "skipped": 0,
            "details": [],
        }

        for user_row in users:
            user_id = user_row["id"]
            try:
                res = await SyncService.run_reconcile_for_user(user_id, db=db)
                if res["status"] == "skipped":
                    results["skipped"] += 1
                    results["details"].append(res)
                else:
                    results["completed"] += 1
                    results["details"].append(
                        {
                            "user_id": user_id,
                            "status": res["status"],
                            "records_processed": res.get("records_processed", 0),
                        }
                    )
            except Exception as exc:
                results["failed"] += 1
                results["details"].append(
                    {"user_id": user_id, "status": "failed", "error": str(exc)[:200]}
                )

        return results

    @staticmethod
    async def run_incremental_all_users() -> dict:
        """Hourly incremental sweep: run incremental sync for every active user."""
        db = get_db()
        users = await SyncService.get_all_active_users(db)
        results: dict[str, Any] = {
            "total": len(users),
            "completed": 0,
            "failed": 0,
            "skipped": 0,
            "details": [],
        }

        for user_row in users:
            user_id = user_row["id"]
            conn = (
                db.table("oauth_connections")
                .select("id")
                .eq("user_id", user_id)
                .eq("provider", "google_health")
                .eq("status", "active")
                .maybe_single()
                .execute()
            )
            if not conn or not conn.data:
                results["skipped"] += 1
                results["details"].append(
                    {"user_id": user_id, "status": "skipped", "reason": "no_active_connection"}
                )
                continue

            try:
                run_info = await SyncService.run_incremental(user_id)
                result_status = run_info["status"]
                bucket = "completed" if result_status == "completed" else "failed"
                results[bucket] += 1
                results["details"].append(
                    {
                        "user_id": user_id,
                        "status": result_status,
                        "records_processed": run_info.get("records_processed", 0),
                    }
                )
            except Exception as exc:
                results["failed"] += 1
                results["details"].append(
                    {"user_id": user_id, "status": "failed", "error": str(exc)[:200]}
                )

        return results

    @staticmethod
    async def get_all_active_users(db) -> list:
        result = db.table("users").select("id").eq("is_active", True).execute()
        return result.data or []

    @staticmethod
    async def get_syncable_active_users(db) -> list:
        """Return active users that also have an active Google Health connection."""
        users = (db.table("users").select("id").eq("is_active", True).execute()).data or []
        conns = (
            db.table("oauth_connections")
            .select("user_id")
            .eq("provider", "google_health")
            .eq("status", "active")
            .execute()
        ).data or []
        active_ids = {row["user_id"] for row in conns}
        return [u for u in users if u["id"] in active_ids]
