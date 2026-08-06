"""Shared slowapi Limiter used by hot-path routers.

Configuration:
- Keyed by client IP (X-Forwarded-For aware via slowapi's ``get_remote_address``).
- In-memory storage by default (fine for single-worker HF Space). Point
  ``RATE_LIMIT_STORAGE_URI`` at a redis:// URL for multi-worker deployments.
- Global default is intentionally loose so normal browsing doesn't trip it;
  individual endpoints declare their own tighter budgets via ``@limiter.limit``.
"""
from __future__ import annotations

import os

from slowapi import Limiter
from slowapi.util import get_remote_address


def _default_limits() -> list[str]:
    raw = os.getenv("RATE_LIMIT_DEFAULT", "300/minute")
    return [raw]


limiter = Limiter(
    key_func=get_remote_address,
    default_limits=_default_limits(),  # type: ignore[arg-type]
    storage_uri=os.getenv("RATE_LIMIT_STORAGE_URI", "memory://"),
    headers_enabled=True,
)
