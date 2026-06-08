# Health Dashboard

**Stack:** FastAPI + React/TypeScript (Vite) + Supabase Postgres + Hugging Face Docker Space  
**Live:** https://findethics-health-dashboard.hf.space

## Layout

```
app/          FastAPI backend — routers, services, schemas
frontend/     React SPA — build output → static/
migrations/   SQL migrations 001–011 (applied on Supabase)
tests/        pytest unit tests
```

## Dev

```bash
# Backend
uvicorn app.main:app --reload          # port 8000

# Frontend (proxies /api/* → 8000)
cd frontend && npm run dev             # port 5173

# Docker
docker build -t health-dashboard .
docker run -p 7860:7860 --env-file .env.docker health-dashboard
```

Env files: `.env` (local), `.env.docker` (Docker), HF Space secrets (prod).

## Status

- **Sprint 1** — complete: OAuth, steps sync, dashboard shell, Docker, CI, live on HF
- **Phase 2** — complete: heart rate, sleep, workouts, weight synced; all data API endpoints live; pg_cron migration ready (enable pg_cron + pg_net extensions in Supabase, then apply migration 011)
- **Phase 3** — complete: AI assistant inline on Overview (Morning Brief, Nightly Brief, Chat); mobile-responsive layout (sidebar drawer, scrollable TopBar, responsive grids/padding)
- **Phase 4–5** — pending: analytics charts, hardening

## Key files

- `app/services/google_fitness_client.py` — all Google Fit API calls
- `app/services/sync_service.py` — backfill + incremental sync for all 5 data types
- `app/api/routers/data.py` — data query endpoints
- `migrations/011_create_supabase_cron.sql` — pg_cron 3h scheduled sync

## Notes

- `/lib/` in `.gitignore` is anchored to root — do NOT change to `lib/` (breaks `frontend/src/lib/`)
- Design doc: `../google-health-dashboard-design-doc-md-peaceful-spring.md`
- Tasks: `../tasks.md`

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- For codebase questions, first run `graphify query "<question>"` when graphify-out/graph.json exists. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
