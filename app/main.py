import asyncio
import logging
import os
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.api.deps import get_db
from app.api.routers import assistant, auth, data, export, mcp_coach, memories, profile, sync
from app.config import get_settings
from app.middleware import install_hardening
from app.rate_limit import limiter
from app.services import sync_jobs
from app.services import worker as job_worker

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage app lifecycle events: start/stop the background job worker."""
    # Register job handlers before the worker starts polling.
    sync_jobs.register_all(job_worker.register_handler)

    # Kick off the worker as a background asyncio task. When lifespan exits
    # we signal it to stop and await its shutdown; the visibility timeout on
    # in-flight jobs means any interrupted work is re-claimable by a fresh
    # worker after the deadline elapses (no more blanket 'mark all running
    # as failed' from the old code path).
    stop_event = asyncio.Event()
    worker_task = asyncio.create_task(
        job_worker.run_forever(stop_event=stop_event),
        name="job-worker",
    )
    app.state.worker_task = worker_task

    try:
        # The MCP Streamable-HTTP transport owns a session manager that must be
        # running for the duration of the app; mounting the sub-app alone does
        # not start it.
        async with mcp_coach.mcp_server.session_manager.run():
            yield
    finally:
        stop_event.set()
        try:
            await asyncio.wait_for(worker_task, timeout=5)
        except asyncio.TimeoutError:
            logger.warning("Worker did not stop in time; cancelling")
            worker_task.cancel()
            try:
                await worker_task
            except (asyncio.CancelledError, Exception):
                pass


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
        # API schema/docs only in debug; production must not advertise its surface.
        docs_url="/api/docs" if settings.debug else None,
        redoc_url="/api/redoc" if settings.debug else None,
        openapi_url="/openapi.json" if settings.debug else None,
    )

    # ---- Rate limiting (must be attached before routers use limiter.limit) ----
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore[arg-type]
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

    # Health-coach MCP server (Streamable HTTP). Mounted before the SPA
    # catch-all so /api/mcp is not swallowed by it. Auth is bearer-token
    # based and handled inside the mounted ASGI app.
    app.mount("/api/mcp", mcp_coach.build_mcp_asgi_app())

    app.state.worker_task = None

    # Health check — useful for the Space's health probe and for smoke tests.
    @app.get("/api/health", include_in_schema=False)
    async def _health():
        db_ok = True
        try:
            get_db().table("job_queue").select("id").limit(1).execute()
        except Exception:
            db_ok = False

        worker_task = getattr(app.state, "worker_task", None)
        worker_ok = worker_task is not None and not worker_task.done()

        if db_ok and worker_ok:
            return {"status": "ok", "db": "ok", "worker": "running"}

        return JSONResponse(
            status_code=503,
            content={
                "status": "degraded",
                "db": "ok" if db_ok else "error",
                "worker": "running" if worker_ok else "stopped",
            },
        )

    # Serve frontend static files
    static_dir = os.path.join(os.path.dirname(__file__), "..", "static")
    if os.path.exists(static_dir):
        # Serve assets
        app.mount(
            "/assets", StaticFiles(directory=os.path.join(static_dir, "assets")), name="assets"
        )

    # Catch-all: JSON 404 for unknown /api/* paths; index.html for SPA routes.
    # Registered unconditionally so the API guard works in all environments.
    @app.api_route(
        "/{full_path:path}",
        methods=["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"],
        include_in_schema=False,
    )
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
