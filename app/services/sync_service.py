import hashlib
import json
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

from app.services.google_fitness_client import GoogleFitnessClient
from app.api.deps import get_db
from app.config import get_settings


class SyncService:

    @staticmethod
    async def run_initial_backfill_task(user_id: str, access_token: str) -> None:
        """Background task: runs initial backfill for all synced domains (Sprint 1: steps only)."""
        db = get_db()
        now = datetime.now(timezone.utc)
        window_start = datetime(2015, 1, 1, tzinfo=timezone.utc)

        # Create sync_run record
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

            records = await SyncService._fetch_and_store_steps(
                db, client, user_id, start_ms, end_ms
            )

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

        # Get last successful sync
        last_run = db.table("sync_runs").select("completed_at").eq("user_id", user_id).eq("status", "completed").order("completed_at", desc=True).limit(1).maybe_single().execute()

        now = datetime.now(timezone.utc)
        if last_run and last_run.data and last_run.data.get("completed_at"):
            last_sync = datetime.fromisoformat(last_run.data["completed_at"].replace("Z", "+00:00"))
            window_start = max(last_sync - timedelta(days=7), now - timedelta(days=30))
        else:
            window_start = now - timedelta(days=30)

        # Get oauth connection to refresh token
        conn = db.table("oauth_connections").select("access_token_encrypted, refresh_token_encrypted, access_token_expires_at").eq("user_id", user_id).eq("provider", "google_health").eq("status", "active").maybe_single().execute()

        if not conn or not conn.data:
            raise ValueError(f"No active OAuth connection for user {user_id}")

        # Refresh access token
        access_token = await GoogleFitnessClient.refresh_access_token(conn.data["refresh_token_encrypted"])

        # Update stored access token
        from app.services.encryption import encrypt
        db.table("oauth_connections").update({
            "access_token_encrypted": encrypt(access_token),
            "last_refresh_at": now.isoformat(),
        }).eq("user_id", user_id).eq("provider", "google_health").execute()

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
            client = GoogleFitnessClient(access_token)
            start_ms = int(window_start.timestamp() * 1000)
            end_ms = int(now.timestamp() * 1000)

            records = await SyncService._fetch_and_store_steps(db, client, user_id, start_ms, end_ms)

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

            # Upsert raw_health_events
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

            # Upsert daily_metrics steps_total
            db.table("daily_metrics").upsert({
                "user_id": user_id,
                "metric_date": date_str,
                "steps_total": steps,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }, on_conflict="user_id,metric_date").execute()

            records_upserted += 1

        return records_upserted

    @staticmethod
    async def get_all_active_users(db) -> list:
        result = db.table("users").select("id").eq("is_active", True).execute()
        return result.data or []
