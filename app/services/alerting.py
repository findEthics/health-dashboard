import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional

import httpx

from app.services.exceptions import TokenRefreshError

logger = logging.getLogger(__name__)


def build_alert_payload(
    user_id: str,
    error: TokenRefreshError,
    run_id: str,
    sync_type: str,
) -> dict:
    return {
        "text": ":rotating_light: *Token Refresh Failure*",
        "attachments": [
            {
                "color": "danger",
                "fields": [
                    {"title": "User ID", "value": user_id, "short": True},
                    {"title": "Error", "value": error.error_details, "short": True},
                    {"title": "Sync Type", "value": sync_type, "short": True},
                    {"title": "Run ID", "value": run_id, "short": True},
                    {
                        "title": "Timestamp",
                        "value": datetime.now(timezone.utc).isoformat(),
                        "short": False,
                    },
                    {
                        "title": "Remediation",
                        "value": "User must re-authenticate at the dashboard.",
                        "short": False,
                    },
                ],
            }
        ],
    }


async def _deliver_alert(webhook_url: str, payload: dict, timeout: int) -> None:
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(webhook_url, json=payload)
            resp.raise_for_status()
    except Exception as exc:
        logger.warning("Alert webhook delivery failed: %s", exc)


async def send_token_refresh_alert(
    user_id: str,
    error: TokenRefreshError,
    run_id: str,
    sync_type: str,
    webhook_url: Optional[str] = None,
    timeout: int = 5,
) -> None:
    if not webhook_url:
        return
    payload = build_alert_payload(user_id, error, run_id, sync_type)
    asyncio.create_task(_deliver_alert(webhook_url, payload, timeout))
