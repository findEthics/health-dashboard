---
title: Health Dashboard
emoji: 🐠
colorFrom: purple
colorTo: purple
sdk: docker
pinned: false
---

# Google Health Analytics Dashboard

A personal health analytics dashboard that syncs data from Google Health API v4 and visualises it with interactive charts.

**Live:** https://findethics-health-dashboard.hf.space

## Features

- Google OAuth 2.0 + Google Health API v4 integration
- 5 synced data types: steps, heart rate (intraday + resting), sleep, workouts, weight
- Incremental sync with 30-day backfill; 3-hour scheduled sync via pg_cron
- Interactive per-metric charts — daily values, 7d/30d rolling averages, day-of-week breakdowns
- AI health assistant
- JSON / CSV data export
- Supabase Postgres backend with row-level security
- Docker deployment on Hugging Face Spaces

## Stack

FastAPI · React/TypeScript (Vite) · Supabase Postgres · Docker · Hugging Face Spaces

## Dev

```bash
# Backend (port 8000)
uvicorn app.main:app --reload

# Frontend (port 5173, proxies /api/* → 8000)
cd frontend && npm run dev

# Docker
docker build -t health-dashboard .
docker run -p 7860:7860 --env-file .env.docker health-dashboard
```

Env files: `.env` (local), `.env.docker` (Docker), HF Space secrets (prod). See `.env.example`.
