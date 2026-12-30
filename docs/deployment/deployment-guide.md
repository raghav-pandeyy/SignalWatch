# SignalWatch — Production Deployment Guide

## 1. Recommended Cloud Topology

- **Frontend (`frontend/`):** Vercel (Next.js App Router). Set `NEXT_PUBLIC_API_URL` to your backend HTTPS URL (e.g., `https://api.signalwatch.yourdomain.com/api/v1`).
- **Backend API & Celery Worker/Beat (`backend/`):** Render, Railway, or Fly.io using `backend/Dockerfile`:
  - **API Service:** `sh -c "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"`
  - **Worker Service:** `celery -A app.core.celery_app:celery_app worker --loglevel=info`
  - **Beat Service:** `celery -A app.core.celery_app:celery_app beat --loglevel=info`
- **Database:** Managed PostgreSQL 16 (Neon, Supabase, or Render Postgres) with TLS (`?sslmode=require`).
- **Redis:** Managed Redis 7 (Upstash or Render Redis) with TLS (`rediss://...`).

---

## 2. Production Environment Variables

| Variable | Requirement |
| :--- | :--- |
| `APP_ENV` | `production` |
| `SECRET_KEY` | 64-char random hex/base64 secret |
| `CREDENTIALS_ENCRYPTION_KEY` | Valid Fernet key (`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`) |
| `DATABASE_URL` | `postgresql+psycopg://user:pass@host:5432/signalwatch?sslmode=require` |
| `REDIS_URL` | `rediss://...` |
| `FRONTEND_ORIGIN` | Exact HTTPS origin of Vercel frontend (no wildcard) |
| `ALLOW_PRIVATE_NETWORK_SOURCES` | `false` (enforces SSRF protection against private/loopback/metadata IPs) |
| `AI_PROVIDER` | `gemini` or `openai` (or `mock` for staging smoke tests) |
| `GEMINI_API_KEY` / `OPENAI_API_KEY` | Secret API key in cloud secret manager |

---

## 3. Backups & Smoke Verification

1. Enable automated daily snapshots on Managed PostgreSQL (point-in-time recovery recommended).
2. After deployment, verify:
   - `GET /api/v1/health` returns `200` with `{"status": "healthy", "services": {"database": "up", "redis": "up"}}`.
   - `GET /api/v1/docs` loads OpenAPI schema.
   - Register an initial organization on `/register`, upload a sample CSV, run profiling, and verify `/dashboard`.
