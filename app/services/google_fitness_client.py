import asyncio
import hashlib
import logging
import random
import httpx
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Coroutine, List
from app.services.exceptions import TokenRefreshError

logger = logging.getLogger(__name__)

BASE_URL = "https://health.googleapis.com/v4/users/me"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"

_RETRYABLE_STATUSES = {429, 500, 502, 503, 504}
_MAX_RETRIES = 3
_BASE_DELAY = 1.0
_429_BASE_DELAY = 2.0
_429_MAX_JITTER = 1.0

# Normalize string activity names returned by the API to canonical form
ACTIVITY_NAME_ALIASES: dict[str, str] = {
    "walk": "Walking",
    "run": "Running",
    "bike": "Cycling",
    "cycle": "Cycling",
    "swim": "Swimming",
    "hike": "Hiking",
    "yoga": "Yoga",
    "hiit": "HIIT",
}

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


def _to_rfc3339(date_str: str) -> str:
    """Convert YYYY-MM-DD to RFC3339 UTC midnight string."""
    return f"{date_str}T00:00:00Z"


def _next_date(date_str: str) -> str:
    """Return the next day as YYYY-MM-DD."""
    d = datetime.strptime(date_str, "%Y-%m-%d").date()
    return (d + timedelta(days=1)).strftime("%Y-%m-%d")


def _rfc3339_to_date(ts) -> str:
    """Extract YYYY-MM-DD from an RFC3339 timestamp or a structured time object."""
    if isinstance(ts, dict):
        ts = ts.get("physicalTime") or ts.get("civilTime", {}).get("date", "") or ""
        if isinstance(ts, dict):
            return f"{ts.get('year', 0):04d}-{ts.get('month', 0):02d}-{ts.get('day', 0):02d}"
    return str(ts)[:10]


def _to_rfc3339_str(ts) -> str:
    """Extract a plain RFC3339 string from a timestamp field (str or structured object)."""
    if isinstance(ts, dict):
        return ts.get("physicalTime") or ""
    return str(ts) if ts else ""


def _chunk_date_range(start_date: str, end_date: str, max_days: int) -> list[tuple[str, str]]:
    chunks = []
    cur = datetime.strptime(start_date, "%Y-%m-%d").date()
    end = datetime.strptime(end_date, "%Y-%m-%d").date()
    while cur <= end:
        chunk_end = min(cur + timedelta(days=max_days - 1), end)
        chunks.append((cur.strftime("%Y-%m-%d"), chunk_end.strftime("%Y-%m-%d")))
        cur = chunk_end + timedelta(days=1)
    return chunks


def _parse_retry_after(response: httpx.Response) -> float | None:
    val = response.headers.get("Retry-After")
    if not val:
        return None
    try:
        return float(val)
    except ValueError:
        try:
            from email.utils import parsedate_to_datetime
            dt = parsedate_to_datetime(val)
            return max(0.0, (dt - datetime.now(timezone.utc)).total_seconds())
        except Exception:
            return None


def _log_4xx_diagnostic(response: httpx.Response) -> None:
    try:
        req = response.request
        body_str = ""
        if req.method in ("POST", "PUT", "PATCH"):
            body_str = f" | body={req.content.decode('utf-8', errors='replace')}"
        logger.debug(
            "HTTP %d %s %s%s | response=%s",
            response.status_code, req.method, req.url, body_str, response.text,
        )
    except Exception as exc:
        logger.debug("Could not log 4xx diagnostic: %s", exc)


async def _with_retry(fn: Callable[[], Coroutine[Any, Any, httpx.Response]]) -> httpx.Response:
    last_exc: Exception | None = None
    for attempt in range(_MAX_RETRIES + 1):
        try:
            resp = await fn()
            if resp.status_code not in _RETRYABLE_STATUSES:
                if 400 <= resp.status_code < 500:
                    _log_4xx_diagnostic(resp)
                resp.raise_for_status()
                return resp
            if attempt == _MAX_RETRIES:
                resp.raise_for_status()
            last_exc = httpx.HTTPStatusError(
                f"HTTP {resp.status_code}",
                request=resp.request,
                response=resp,
            )
        except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError) as exc:
            if attempt == _MAX_RETRIES:
                raise
            last_exc = exc

        is_429 = (
            isinstance(last_exc, httpx.HTTPStatusError)
            and last_exc.response.status_code == 429
        )
        if is_429:
            retry_after = _parse_retry_after(last_exc.response)
            if retry_after is not None:
                delay = max(retry_after, _429_BASE_DELAY * (2 ** attempt))
                logger.warning(
                    "Google API rate limited (attempt %d/%d), Retry-After=%.0fs, retrying in %.1fs",
                    attempt + 1, _MAX_RETRIES + 1, retry_after, delay,
                )
            else:
                delay = _429_BASE_DELAY * (2 ** attempt) + random.uniform(0, _429_MAX_JITTER)
                logger.warning(
                    "Google API rate limited (attempt %d/%d), retrying in %.1fs",
                    attempt + 1, _MAX_RETRIES + 1, delay,
                )
        else:
            delay = _BASE_DELAY * (2 ** attempt) + random.uniform(0, 0.5)
            logger.warning(
                "Google API transient error (attempt %d/%d), retrying in %.1fs: %s",
                attempt + 1, _MAX_RETRIES + 1, delay, last_exc,
            )
        await asyncio.sleep(delay)

    raise last_exc  # type: ignore[misc]


class GoogleHealthClient:
    def __init__(self, access_token: str):
        self.access_token = access_token
        self._headers = {"Authorization": f"Bearer {access_token}"}

    # ------------------------------------------------------------------
    # Steps
    # ------------------------------------------------------------------

    async def get_steps_daily(self, start_date: str, end_date: str) -> List[dict]:
        url = f"{BASE_URL}/dataTypes/steps/dataPoints:rollUp"
        results = []
        async with httpx.AsyncClient(timeout=30.0) as client:
            for chunk_start, chunk_end in _chunk_date_range(start_date, end_date, 90):
                body: dict = {
                    "range": {
                        "startTime": _to_rfc3339(chunk_start),
                        "endTime": _to_rfc3339(_next_date(chunk_end)),
                    },
                    "windowSize": "86400s",
                }
                page_token: str | None = None
                while True:
                    if page_token:
                        body["pageToken"] = page_token
                    resp = await _with_retry(lambda: client.post(url, json=body, headers=self._headers))
                    data = resp.json()
                    for pt in data.get("rollupDataPoints", []):
                        date_str = _rfc3339_to_date(pt.get("startTime", ""))
                        steps_obj = pt.get("steps", {})
                        steps = int(steps_obj.get("countSum") or steps_obj.get("count") or 0)
                        results.append({"date": date_str, "steps": steps})
                    page_token = data.get("nextPageToken")
                    if not page_token:
                        break
        return results

    async def get_steps_intraday(self, date_str: str) -> List[dict]:
        url = f"{BASE_URL}/dataTypes/steps/dataPoints"
        next_day = _next_date(date_str)
        params = {
            "filter": (
                f'interval.civil_start_time >= "{date_str}" '
                f'AND interval.civil_start_time < "{next_day}"'
            )
        }
        results = []
        page_token: str | None = None
        async with httpx.AsyncClient(timeout=30.0) as client:
            while True:
                if page_token:
                    params["pageToken"] = page_token
                resp = await _with_retry(lambda: client.get(url, params=params, headers=self._headers))
                data = resp.json()
                results.extend(data.get("dataPoints", []))
                page_token = data.get("nextPageToken")
                if not page_token:
                    break
        return results

    # ------------------------------------------------------------------
    # Heart rate
    # ------------------------------------------------------------------

    async def get_heart_rate_daily(self, start_date: str, end_date: str) -> List[dict]:
        rollup_url = f"{BASE_URL}/dataTypes/heart-rate/dataPoints:rollUp"
        resting_url = f"{BASE_URL}/dataTypes/daily-resting-heart-rate/dataPoints"

        rollup_by_date: dict[str, dict] = {}
        resting_by_date: dict[str, float] = {}

        async with httpx.AsyncClient(timeout=30.0) as client:
            # Chunk by 14 days — Google hard limit for heart-rate rollUp
            for chunk_start, chunk_end in _chunk_date_range(start_date, end_date, 14):
                rollup_body: dict = {
                    "range": {
                        "startTime": _to_rfc3339(chunk_start),
                        "endTime": _to_rfc3339(_next_date(chunk_end)),
                    },
                    "windowSize": "86400s",
                }
                page_token: str | None = None
                while True:
                    if page_token:
                        rollup_body["pageToken"] = page_token
                    resp = await _with_retry(lambda: client.post(rollup_url, json=rollup_body, headers=self._headers))
                    data = resp.json()
                    for pt in data.get("rollupDataPoints", []):
                        d = _rfc3339_to_date(pt.get("startTime", ""))
                        hr = pt.get("heartRate", {})
                        rollup_by_date[d] = {
                            "hr_avg": float(hr.get("beatsPerMinuteAvg", 0) or 0),
                            "hr_max": float(hr.get("beatsPerMinuteMax", 0) or 0),
                        }
                    page_token = data.get("nextPageToken")
                    if not page_token:
                        break

            # Fetch resting HR — no server-side filter (interval.startTime filter is unsupported
            # for this data type); filter by date client-side instead.
            try:
                page_token = None
                while True:
                    params: dict = {}
                    if page_token:
                        params["pageToken"] = page_token
                    resp = await _with_retry(lambda: client.get(resting_url, params=params, headers=self._headers))
                    data = resp.json()
                    stop_paging = False
                    for pt in data.get("dataPoints", []):
                        rhr = pt.get("dailyRestingHeartRate", {})
                        date_obj = rhr.get("date", {})
                        if not date_obj:
                            continue
                        d = f"{date_obj.get('year', 0):04d}-{date_obj.get('month', 0):02d}-{date_obj.get('day', 0):02d}"
                        if d < start_date:
                            stop_paging = True
                            continue
                        if d > end_date:
                            continue
                        bpm = float(rhr.get("beatsPerMinute", 0) or 0)
                        resting_by_date[d] = bpm
                    page_token = data.get("nextPageToken")
                    if not page_token or stop_paging:
                        break
            except Exception:
                pass  # resting HR unavailable; rollup avg/max still returned

        all_dates = sorted(set(rollup_by_date) | set(resting_by_date))
        return [
            {
                "date": d,
                "hr_avg": rollup_by_date.get(d, {}).get("hr_avg", 0.0),
                "hr_max": rollup_by_date.get(d, {}).get("hr_max", 0.0),
                "hr_resting": resting_by_date.get(d, 0.0),
            }
            for d in all_dates
        ]

    async def get_heart_rate_intraday(self, date_str: str) -> List[dict]:
        # HR intraday supports filter on sampleTime.physicalTime
        url = f"{BASE_URL}/dataTypes/heart-rate/dataPoints"
        next_day = _next_date(date_str)
        results = []
        page_token: str | None = None
        async with httpx.AsyncClient(timeout=30.0) as client:
            while True:
                params: dict = {
                    "filter": (
                        f'sampleTime.physicalTime >= "{_to_rfc3339(date_str)}" '
                        f'AND sampleTime.physicalTime < "{_to_rfc3339(next_day)}"'
                    )
                }
                if page_token:
                    params["pageToken"] = page_token
                resp = await _with_retry(lambda: client.get(url, params=params, headers=self._headers))
                data = resp.json()
                for pt in data.get("dataPoints", []):
                    ts = pt.get("heartRate", {}).get("sampleTime", {})
                    physical_time = ts.get("physicalTime", "") if isinstance(ts, dict) else str(ts)
                    pt_date = physical_time[:10]
                    if pt_date == date_str:
                        results.append(pt)
                page_token = data.get("nextPageToken")
                if not page_token:
                    break
        return results

    # ------------------------------------------------------------------
    # Sleep
    # ------------------------------------------------------------------

    async def get_sleep_sessions(self, start_date: str, end_date: str) -> List[dict]:
        # Sleep supports filter on interval.startTime
        url = f"{BASE_URL}/dataTypes/sleep/dataPoints"
        next_day = _next_date(end_date)
        results = []
        page_token: str | None = None
        async with httpx.AsyncClient(timeout=30.0) as client:
            while True:
                params: dict = {
                    "filter": (
                        f'interval.startTime >= "{_to_rfc3339(start_date)}" '
                        f'AND interval.startTime < "{_to_rfc3339(next_day)}"'
                    )
                }
                if page_token:
                    params["pageToken"] = page_token
                resp = await _with_retry(lambda: client.get(url, params=params, headers=self._headers))
                data = resp.json()
                raw_points = data.get("dataPoints", [])
                logger.info("Sleep API response: %d dataPoints, keys=%s", len(raw_points), list(data.keys()))
                if raw_points:
                    logger.info("Sleep first dataPoint sample: %s", raw_points[0])
                for pt in raw_points:
                    sleep = pt.get("sleep", {})
                    interval = sleep.get("interval", {})
                    start_time = interval.get("startTime", "")
                    pt_date = start_time[:10]
                    if pt_date < start_date or pt_date >= next_day:
                        logger.warning("Sleep point filtered out: pt_date=%s, window=%s..%s", pt_date, start_date, next_day)
                        continue
                    end_time = interval.get("endTime", "")
                    summary = sleep.get("summary", {})
                    minutes = float(summary.get("minutesAsleep", 0) or 0)
                    logger.info("Sleep point accepted: start=%s end=%s minutes=%s summary_keys=%s", start_time, end_time, minutes, list(summary.keys()))
                    results.append({
                        "id": pt.get("name", ""),
                        "startTime": start_time,
                        "endTime": end_time,
                        "duration_minutes": minutes,
                        "name": "Sleep",
                    })
                page_token = data.get("nextPageToken")
                if not page_token:
                    break
        logger.info("Sleep fetch complete: %d sessions for %s..%s", len(results), start_date, end_date)
        return results

    # ------------------------------------------------------------------
    # Workouts
    # ------------------------------------------------------------------

    async def get_workout_sessions(self, start_date: str, end_date: str) -> List[dict]:
        url = f"{BASE_URL}/dataTypes/exercise/dataPoints"
        params = {
            "filter": (
                f'interval.civil_start_time >= "{start_date}" '
                f'AND interval.civil_start_time <= "{end_date}"'
            )
        }
        results = []
        page_token: str | None = None
        async with httpx.AsyncClient(timeout=30.0) as client:
            while True:
                if page_token:
                    params["pageToken"] = page_token
                resp = await _with_retry(lambda: client.get(url, params=params, headers=self._headers))
                data = resp.json()
                for pt in data.get("dataPoints", []):
                    exercise = pt.get("exercise", {})
                    interval = exercise.get("interval", {})
                    metrics = exercise.get("metricsSummary", {})
                    exercise_type_raw = exercise.get("exerciseType", 4)
                    # API returns exerciseType as string (e.g., "WALKING", "RUNNING", "HIIT") or int
                    try:
                        activity_type = int(exercise_type_raw)
                        activity_name = ACTIVITY_TYPE_NAMES.get(activity_type, f"Activity {activity_type}")
                    except (ValueError, TypeError):
                        activity_type = exercise_type_raw
                        raw_str = str(exercise_type_raw)
                        activity_name = (
                            ACTIVITY_NAME_ALIASES.get(raw_str.lower())
                            or exercise.get("displayName")
                            or raw_str.title()
                        )
                    active_duration = exercise.get("activeDuration", metrics.get("activeDuration", "0s"))
                    duration_minutes = float(active_duration.rstrip("s")) / 60 if isinstance(active_duration, str) and active_duration.endswith("s") else 0.0
                    results.append({
                        "id": pt.get("name", ""),
                        "activityType": activity_type,
                        "name": activity_name,
                        "startTime": _to_rfc3339_str(interval.get("startTime", "")),
                        "endTime": _to_rfc3339_str(interval.get("endTime", "")),
                        "duration_minutes": duration_minutes,
                    })
                page_token = data.get("nextPageToken")
                if not page_token:
                    break
        return results

    # ------------------------------------------------------------------
    # Weight
    # ------------------------------------------------------------------

    async def get_weight(self, start_date: str, end_date: str) -> List[dict]:
        url = f"{BASE_URL}/dataTypes/weight/dataPoints:rollUp"
        results = []
        async with httpx.AsyncClient(timeout=30.0) as client:
            for chunk_start, chunk_end in _chunk_date_range(start_date, end_date, 90):
                body: dict = {
                    "range": {
                        "startTime": _to_rfc3339(chunk_start),
                        "endTime": _to_rfc3339(_next_date(chunk_end)),
                    },
                    "windowSize": "86400s",
                }
                page_token: str | None = None
                while True:
                    if page_token:
                        body["pageToken"] = page_token
                    resp = await _with_retry(lambda: client.post(url, json=body, headers=self._headers))
                    data = resp.json()
                    for pt in data.get("rollupDataPoints", []):
                        date_str = _rfc3339_to_date(pt.get("startTime", ""))
                        grams = float(pt.get("weight", {}).get("weightGramsAvg", 0) or 0)
                        if date_str and grams:
                            results.append({
                                "date": date_str,
                                "weight_kg": grams / 1000,
                            })
                    page_token = data.get("nextPageToken")
                    if not page_token:
                        break
        return results

    # ------------------------------------------------------------------
    # Body fat
    # ------------------------------------------------------------------

    async def get_body_fat(self, start_date: str, end_date: str) -> List[dict]:
        # GET /dataTypes/body-fat/dataPoints — supports filter on sampleTime.physicalTime
        url = f"{BASE_URL}/dataTypes/body-fat/dataPoints"
        next_day = _next_date(end_date)
        results = []
        page_token: str | None = None
        async with httpx.AsyncClient(timeout=30.0) as client:
            while True:
                params: dict = {
                    "filter": (
                        f'sampleTime.physicalTime >= "{_to_rfc3339(start_date)}" '
                        f'AND sampleTime.physicalTime < "{_to_rfc3339(next_day)}"'
                    )
                }
                if page_token:
                    params["pageToken"] = page_token
                resp = await _with_retry(lambda: client.get(url, params=params, headers=self._headers))
                data = resp.json()
                for pt in data.get("dataPoints", []):
                    bf = pt.get("bodyFat", {})
                    ts = bf.get("sampleTime", {})
                    physical_time = ts.get("physicalTime", "") if isinstance(ts, dict) else str(ts)
                    pt_date = physical_time[:10]
                    if not pt_date or pt_date < start_date or pt_date >= next_day:
                        continue
                    pct = float(bf.get("percentage", 0) or 0)
                    if pct > 0:
                        results.append({"date": pt_date, "body_fat_pct": round(pct, 2)})
                page_token = data.get("nextPageToken")
                if not page_token:
                    break
        return results

    # ------------------------------------------------------------------
    # Auth helpers
    # ------------------------------------------------------------------

    @staticmethod
    async def refresh_access_token(encrypted_refresh_token: str) -> str:
        from app.services.encryption import decrypt
        from app.config import get_settings
        settings = get_settings()
        refresh_token = decrypt(encrypted_refresh_token)
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await _with_retry(lambda: client.post(GOOGLE_TOKEN_URL, data={
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                }))
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in (400, 401, 403):
                    try:
                        error_data = exc.response.json()
                        error = error_data.get("error", "unknown_error")
                        error_description = error_data.get("error_description", "No details provided")
                        error_details = f"{error}: {error_description}"
                    except (ValueError, KeyError):
                        error_details = f"HTTP {exc.response.status_code}: {exc.response.text}"
                    raise TokenRefreshError(error_details=error_details, is_permanent=True)
                raise
            return resp.json()["access_token"]

    @staticmethod
    def compute_hash(payload: dict) -> str:
        import json
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
