import hashlib
import httpx
from datetime import datetime, timezone
from typing import List

BASE_URL = "https://www.googleapis.com/fitness/v1/users/me"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"

class GoogleFitnessClient:
    def __init__(self, access_token: str):
        self.access_token = access_token
        self._headers = {"Authorization": f"Bearer {access_token}"}

    async def get_steps_daily(self, start_ms: int, end_ms: int) -> List[dict]:
        """Fetch daily step aggregates. Returns list of {date: str, steps: int}."""
        url = f"{BASE_URL}/dataset:aggregate"
        body = {
            "aggregateBy": [{"dataTypeName": "com.google.step_count.delta"}],
            "bucketByTime": {"durationMillis": 86400000},
            "startTimeMillis": start_ms,
            "endTimeMillis": end_ms,
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json=body, headers=self._headers)
            resp.raise_for_status()
            data = resp.json()

        results = []
        for bucket in data.get("bucket", []):
            start_ms_bucket = int(bucket["startTimeMillis"])
            dt = datetime.fromtimestamp(start_ms_bucket / 1000, tz=timezone.utc)
            date_str = dt.strftime("%Y-%m-%d")
            steps = 0
            for ds in bucket.get("dataset", []):
                for point in ds.get("point", []):
                    for val in point.get("value", []):
                        steps += val.get("intVal", 0)
            results.append({"date": date_str, "steps": steps})
        return results

    async def get_steps_intraday(self, date_str: str) -> List[dict]:
        """Fetch intraday step data for a given date (YYYY-MM-DD)."""
        dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        start_ns = int(dt.timestamp() * 1e9)
        end_ns = start_ns + 86400 * int(1e9) - 1
        url = f"{BASE_URL}/dataSources/derived:com.google.step_count.delta:com.google.android.gms:estimated_steps/datasets/{start_ns}-{end_ns}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(url, headers=self._headers)
            resp.raise_for_status()
            return resp.json().get("point", [])

    async def get_heart_rate_daily(self, start_ms: int, end_ms: int) -> List[dict]:
        url = f"{BASE_URL}/dataset:aggregate"
        body = {
            "aggregateBy": [{"dataTypeName": "com.google.heart_rate.bpm"}],
            "bucketByTime": {"durationMillis": 86400000},
            "startTimeMillis": start_ms,
            "endTimeMillis": end_ms,
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json=body, headers=self._headers)
            resp.raise_for_status()
            return resp.json().get("bucket", [])

    async def get_heart_rate_intraday(self, date_str: str) -> List[dict]:
        dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        start_ns = int(dt.timestamp() * 1e9)
        end_ns = start_ns + 86400 * int(1e9) - 1
        url = f"{BASE_URL}/dataSources/derived:com.google.heart_rate.bpm:com.google.android.gms:merge_heart_rate_bpm/datasets/{start_ns}-{end_ns}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(url, headers=self._headers)
            resp.raise_for_status()
            return resp.json().get("point", [])

    async def get_sleep_sessions(self, start_ms: int, end_ms: int) -> List[dict]:
        start_iso = datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc).isoformat()
        end_iso = datetime.fromtimestamp(end_ms / 1000, tz=timezone.utc).isoformat()
        url = f"{BASE_URL}/sessions"
        params = {"startTime": start_iso, "endTime": end_iso, "activityType": 72}
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(url, params=params, headers=self._headers)
            resp.raise_for_status()
            return resp.json().get("session", [])

    async def get_workout_sessions(self, start_ms: int, end_ms: int) -> List[dict]:
        start_iso = datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc).isoformat()
        end_iso = datetime.fromtimestamp(end_ms / 1000, tz=timezone.utc).isoformat()
        url = f"{BASE_URL}/sessions"
        params = {"startTime": start_iso, "endTime": end_iso}
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(url, params=params, headers=self._headers)
            resp.raise_for_status()
            sessions = resp.json().get("session", [])
        return [s for s in sessions if s.get("activityType") != 72]

    async def get_weight(self, start_ms: int, end_ms: int) -> List[dict]:
        url = f"{BASE_URL}/dataset:aggregate"
        body = {
            "aggregateBy": [{"dataTypeName": "com.google.weight"}],
            "bucketByTime": {"durationMillis": 86400000},
            "startTimeMillis": start_ms,
            "endTimeMillis": end_ms,
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json=body, headers=self._headers)
            resp.raise_for_status()
            return resp.json().get("bucket", [])

    @staticmethod
    async def refresh_access_token(encrypted_refresh_token: str) -> str:
        """Decrypt refresh token, get new access token. Returns new access_token."""
        from app.services.encryption import decrypt
        from app.config import get_settings
        settings = get_settings()
        refresh_token = decrypt(encrypted_refresh_token)
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(GOOGLE_TOKEN_URL, data={
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            })
            resp.raise_for_status()
            return resp.json()["access_token"]

    @staticmethod
    def compute_hash(payload: dict) -> str:
        import json
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
