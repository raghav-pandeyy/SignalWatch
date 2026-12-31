# SignalWatch

**AI-Powered Data Observability, Quality Monitoring & Incident Investigation Platform**

SignalWatch monitors PostgreSQL databases and CSV datasets to detect silent data failures—unexpected `NULL` spikes, stalled pipelines, volume drops, schema drift, and statistical anomalies—and uses AI strictly as an *advisory investigator* grounded in deterministic evidence.

---

## Core Engineering Principle

> **Deterministic Python code and statistical methods perform 100% of validation, profiling, and anomaly detection.**  
> **AI (LLMs) interprets the collected evidence, explains incidents in plain language, and recommends investigation steps—never inventing metrics or declaring data healthy/unhealthy.**

---

## Main Features

- **Multi-Tenant SaaS & RBAC:** Organization isolation (`X-Organization-ID`) with `ADMIN`, `DATA_ENGINEER`, and `VIEWER` roles enforced on the backend.
- **Data Sources:** Read-only PostgreSQL connections (Fernet-encrypted credentials, SSRF protection, `SET TRANSACTION READ ONLY`, statement timeouts) and versioned CSV uploads.
- **Automated Profiling:** Memory-safe SQL pushdown (`TABLESAMPLE` on >1M rows) and streaming CSV profiling (Welford + reservoir sampling) with historical run comparisons.
- **Deterministic Quality Engine:** Modular `RuleEvaluator` registry covering Completeness, Uniqueness, Validity, Freshness, Volume, and Schema Consistency.
- **Baseline & Anomaly Detection:** Rolling Z-score, IQR, practical-significance guard, percentage deviation, and Isolation Forest (`N >= 30`) with `N >= 7` minimum baseline guard.
- **Schema Drift & Incident Management:** Versioned schema diffs, atomic partial-unique-index incident deduplication, lifecycle transitions (`OPEN` -> `INVESTIGATING` -> `RESOLVED` / `IGNORED`), assignments, and comments.
- **AI Incident Investigation:** Sanitized `EvidencePackage`, Pydantic-validated `IncidentInvestigationReport`, prompt-injection delimiters, Gemini/OpenAI provider abstraction, and deterministic `MockAIProvider`.
- **Observability Dashboard & Notifications:** Real-time Overall Data Quality Score, Recharts trend visualizations, and deduplicated in-app notifications.

---

## Technology Stack

- **Frontend:** Next.js 15 (App Router), TypeScript (strict), Tailwind CSS, React Hook Form, Zod, Recharts, Vitest, React Testing Library
- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, Pytest, Ruff
- **Database & Queue:** PostgreSQL 16, Redis 7, Celery (Worker + Beat)
- **Data & ML:** NumPy, SciPy, Scikit-learn
- **AI:** Gemini REST API / OpenAI API + `MockAIProvider`
- **Infrastructure:** Docker, Docker Compose, GitHub Actions CI

---

## Local Setup (Docker Compose)

```bash
cp .env.example .env
docker compose up --build
```

- Frontend: `http://localhost:3000`
- Backend API Docs: `http://localhost:8000/api/v1/docs`
- Health Check: `http://localhost:8000/api/v1/health`

### Live Deployment

- Frontend: https://signalwatch-frontend.vercel.app
- Backend API Docs: https://signalwatch-api-nmfx.onrender.com/api/v1/docs
- Health Check: https://signalwatch-api-nmfx.onrender.com/api/v1/health

### Seed Demonstration Data
```bash
cd backend
python ../scripts/seed_and_eval/seed_demo.py
```
Demo accounts (password: `DemoPass123!`):
- `admin@demo.signalwatch.io` (`ADMIN`)
- `engineer@demo.signalwatch.io` (`DATA_ENGINEER`)
- `viewer@demo.signalwatch.io` (`VIEWER`)

---

## Testing Instructions

### Backend (`backend/`)
```bash
ruff check app tests
pytest -v
```

### Frontend (`frontend/`)
```bash
npm test
npx tsc --noEmit
npm run build
```

---

## Architecture & Documentation

- [Product Requirements Document](docs/requirements/prd.md)
- [System Architecture](docs/architecture/system-architecture.md)
- [Database Architecture & ER Diagram](docs/architecture/database-architecture.md)
- [REST API Architecture](docs/api/api-architecture.md)
- [Observability, Anomaly & Schema Drift Engine](docs/architecture/observability-engine.md)
- [AI Investigation Architecture](docs/architecture/ai-architecture.md)
- [Security Architecture](docs/architecture/security-architecture.md)
- [Testing Strategy](docs/testing/testing-strategy.md)
- [AI & Anomaly Evaluation Rubric](docs/ai-evaluation/evaluation-rubric.md)
- [Deployment Guide](docs/deployment/deployment-guide.md)
- [Architecture Decision Records](docs/decisions/adr-001-modular-monolith-and-stack.md)

---

## Known Limitations

- External connectors are scoped to PostgreSQL and CSV in the MVP (Snowflake/BigQuery/S3 deferred).
- Notification delivery is in-app in the MVP (`NotificationChannel` ABC is ready for Email/Slack/Webhooks).
- On this development host without local Docker/PostgreSQL/Redis daemons, backend tests were executed against SQLite (with Alembic migrations) and `fakeredis`, and external PostgreSQL connections were verified against mocked `psycopg.connect`.
