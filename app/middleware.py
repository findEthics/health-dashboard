"""Small first-party middleware & helpers for hardening the FastAPI app.

Kept intentionally lightweight — no new heavy runtime deps beyond ``slowapi``
which is already Python-only.
"""
from __future__ import annotations

import os
from typing import Iterable

from fastapi import FastAPI, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import Response


# Default CSP — deliberately conservative for an SPA served from the same
# origin as the API. Loosen via env if the frontend adds inline scripts, HF
# analytics, etc. (script-src 'self' works because Vite emits hashed assets.)
_DEFAULT_CSP = (
    "default-src 'self'; "
    "img-src 'self' data: blob: https:; "
    "style-src 'self' 'unsafe-inline'; "
    "script-src 'self'; "
    "connect-src 'self' https://*.supabase.co https://*.googleapis.com; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach a standard set of security response headers.

    HSTS is only set when the request arrived over HTTPS (or was forwarded
    as such), because setting it on plain-HTTP dev traffic can lock people
    out of their own dashboards during local iteration.
    """

    def __init__(self, app, csp: str | None = None) -> None:
        super().__init__(app)
        self._csp = csp or _DEFAULT_CSP

    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)
        h = response.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        h.setdefault(
            "Permissions-Policy",
            "geolocation=(), microphone=(), camera=(), payment=()",
        )
        h.setdefault("Content-Security-Policy", self._csp)

        # Only advertise HSTS when the client actually reached us over TLS.
        proto = request.headers.get("x-forwarded-proto", request.url.scheme)
        if proto == "https":
            h.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return response


def _parse_hosts(raw: str) -> list[str]:
    return [h.strip() for h in raw.split(",") if h.strip()]


def install_hardening(app: FastAPI, *, debug: bool) -> None:
    """Wire security headers + host allow-list onto the FastAPI app.

    Env knobs (all optional):
      ALLOWED_HOSTS       comma-separated Host header allow-list.
                          Defaults to the HF Space + localhost.
      CONTENT_SECURITY_POLICY   override the CSP string.
    """
    hosts_env = os.getenv("ALLOWED_HOSTS", "").strip()
    if hosts_env:
        allowed_hosts: Iterable[str] = _parse_hosts(hosts_env)
    else:
        allowed_hosts = [
            "findethics-health-dashboard.hf.space",
            "localhost",
            "127.0.0.1",
            "testserver",  # starlette TestClient
        ]
        if debug:
            allowed_hosts = list(allowed_hosts) + ["*"]

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(allowed_hosts))
    app.add_middleware(
        SecurityHeadersMiddleware,
        csp=os.getenv("CONTENT_SECURITY_POLICY") or None,
    )
