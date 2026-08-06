import os
import logging
import traceback
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi import _rate_limit_exceeded_handler

from app.api.routers import auth, sync, data, assistant, export, profile, memories
from app.config import get_settings
from app.middleware import install_hardening
from app.rate_limit import limiter

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage app lifecycle events."""
    # On startup, any sync_run left in 'running' state means the server was killed
    # mid-sync. Mark them failed so they don't permanently block future cron runs.
    try:
        from app.api.deps import get_db
        from datetime import datetime, timezone
        db = get_db()
        now = datetime.now(timezone.utc).isoformat()
        db.table("sync_runs").update({
            "status": "failed",
            "completed_at": now,
            "error_message": "Marked failed - stuck running state, server likely restarted mid-run",
        }).eq("status", "running").execute()
    except Exception as e:
        logger.warning("Startup stuck-run cleanup failed: %s", e)
    yield


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
    )

    # ---- Rate limiting (must be attached before routers use limiter.limit) ----
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.add_middleware(SlowAPIMiddleware)

    # ---- Security headers + TrustedHost ----
    install_hardening(app, debug=settings.debug)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        # Log full detail server-side, but never echo it to the client — the old
        # behaviour leaked internal exception messages (which for supabase-py
        # commonly include table/column names and occasionally token fragments).
        logger.error("Unhandled exception: %s\n%s", exc, traceback.format_exc())
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    # Configure CORS. Frontend origin is configurable via env for prod.
    cors_origins_env = os.getenv("CORS_ALLOW_ORIGINS", "").strip()
    if cors_origins_env:
        cors_origins = [o.strip() for o in cors_origins_env.split(",") if o.strip()]
    else:
        cors_origins = ["http://localhost:5173", "http://localhost:7860"]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include routers
    app.include_router(auth.router)
    app.include_router(sync.router)
    app.include_router(data.router)
    app.include_router(assistant.router)
    app.include_router(export.router)
    app.include_router(profile.router)
    app.include_router(memories.router)

    # Health check — useful for the Space's health probe and for smoke tests.
    @app.get("/api/health", include_in_schema=False)
    async def _health():
        return {"status": "ok"}

    # Serve frontend static files
    static_dir = os.path.join(os.path.dirname(__file__), "..", "static")
    if os.path.exists(static_dir):
        # Serve assets
        app.mount(
            "/assets",
            StaticFiles(directory=os.path.join(static_dir, "assets")),
            name="assets"
        )

    # Catch-all: JSON 404 for unknown /api/* paths; index.html for SPA routes.
    # Registered unconditionally so the API guard works in all environments.
    @app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"], include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        if os.path.exists(static_dir):
            index = os.path.join(static_dir, "index.html")
            if os.path.exists(index):
                return FileResponse(index)
        raise HTTPException(status_code=404, detail="Not found")

    return app


app = create_app()
