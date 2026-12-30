# SignalWatch — System Architecture

## 1. Architectural Style

SignalWatch uses a **Modular Monolith with a Separate Asynchronous Worker** architecture. This avoids premature microservice overhead while enforcing clean domain boundaries inside the backend (`auth`, `sources`, `datasets`, `profiling`, `rules`, `anomalies`, `schema_drift`, `incidents`, `ai_investigation`, `notifications`, `dashboard`).

---

## 2. Overall System Diagram

```mermaid
flowchart TB
    User["User (Browser)"] --> NextJS["Next.js App Router Frontend\n(TypeScript, Tailwind, shadcn/ui, Recharts)"]
    NextJS -->|"HTTPS / REST JSON\nJWT + Correlation ID"| FastAPI["FastAPI Backend API\n(Modular Monolith)"]

    subgraph Backend_Core ["Backend Application & Domain Modules"]
        FastAPI --> Auth["Auth & RBAC"]
        FastAPI --> Sources["Data Sources & Discovery"]
        FastAPI --> Profiling["Profiling & Schema Drift"]
        FastAPI --> Rules["Quality Rule Engine"]
        FastAPI --> Incidents["Incident & Notification Service"]
        FastAPI --> AI["AI Investigation Service"]
    end

    FastAPI -->|"SQLAlchemy 2.x"| Postgres[("PostgreSQL\n(App Metadata, Profiles,\nObservations, Incidents)")]
    FastAPI -->|"Enqueue Tasks"| Redis[("Redis\n(Broker & Result Backend)")]

    Beat["Celery Beat\n(Scheduler)"] -->|"Periodic Schedules"| Redis
    Redis -->|"Consume Tasks"| Worker["Celery Worker\n(Profiling, Rules, Anomalies, AI)"]

    Worker -->|"SQLAlchemy 2.x"| Postgres
    Worker -->|"Read-Only TLS\nTimeout & Identifier Safe"| ExtPG[("External PostgreSQL\nData Sources")]
    Worker -->|"Read Stored CSVs"| FileStore["Local / Object Storage\n(Uploaded CSVs)"]
    Worker -->|"Structured Output API\n(Sanitized Evidence)"| LLM["LLM Provider\n(Gemini / OpenAI / Mock)"]
```

---

## 3. Component Responsibilities

| Component | Responsibility |
| :--- | :--- |
| **Next.js Frontend** | App Router UI, forms (React Hook Form + Zod), data tables (TanStack Table), charts (Recharts), auth session handling. Never holds DB credentials. |
| **FastAPI API** | REST endpoints, Pydantic validation, JWT authentication, RBAC enforcement, organization scoping, rate limiting, task enqueueing. |
| **PostgreSQL (Primary)** | Normalized storage for tenants, users, encrypted source configs, dataset metadata, schema versions, profiling history, rule runs, metric observations, anomalies, incidents, AI reports, notifications. |
| **Redis** | Celery message broker, task state/deduplication locks, and API rate-limit counters. |
| **Celery Worker** | Executes heavy/periodic workloads: external DB profiling, CSV parsing, rule evaluation, baseline & anomaly computation, schema drift checks, and AI investigation calls. |
| **Celery Beat** | Triggers scheduled dataset monitoring runs based on configured frequencies. |
| **File Storage** | Stores validated CSV uploads in an isolated directory (`uploads/<org_id>/<dataset_id>/`) or S3-compatible bucket in production. |
| **LLM Provider** | External Gemini/OpenAI API (or local Mock provider) invoked strictly for incident explanation generation. |

---

## 4. Data Flow Through the System

### Flow 1: Data Source Connection & Discovery
1. `DATA_ENGINEER` submits PostgreSQL connection details (or uploads CSV) via Next.js.
2. FastAPI validates input, checks SSRF rules (blocks private/loopback/link-local IPs in production unless explicitly allowed in dev), encrypts credentials with Fernet/AES, and persists `data_sources`.
3. FastAPI tests connectivity using a short-lived read-only transaction (`SET TRANSACTION READ ONLY`) and statement timeout.
4. Discovery inspects `information_schema.tables` and `information_schema.columns` (or parses CSV headers/types) and registers `monitored_datasets` and initial `schema_versions`.

### Flow 2: Scheduled Monitoring & Observability Pipeline
1. Celery Beat enqueues `run_dataset_monitoring(dataset_id)` into Redis.
2. Celery Worker acquires an idempotency lock (`monitoring_lock:<dataset_id>`) so overlapping runs do not collide.
3. **Profiling:** Worker executes SQL pushdown aggregations on external PostgreSQL (or chunked Pandas on CSV) to compute dataset & column metrics, saving `profiling_runs` and `column_profiles`.
4. **Schema Drift:** Worker compares current schema against latest `schema_versions` row. If changed, persists a new version and evaluates schema drift rules.
5. **Metric Observations:** Worker appends immutable rows to `metric_observations` (`row_count`, `null_pct`, `mean`, `freshness_age_seconds`, etc.).
6. **Quality Rules:** Worker evaluates all enabled `quality_rules` deterministically and persists `quality_check_runs`.
7. **Anomaly Detection:** If historical observations `>= min_observations`, worker computes baseline statistics and runs Z-score / IQR / % deviation (and Isolation Forest when applicable), persisting `anomaly_detections`.
8. **Incident & Notification:** Any `FAIL` rule, breaking schema drift, or `MEDIUM+` anomaly triggers the Incident Service, which deduplicates against active `OPEN`/`INVESTIGATING` incidents or creates a new incident and emits an in-app `notifications` record.

### Flow 3: AI Incident Investigation
1. User clicks **Generate AI Investigation** on an Incident.
2. FastAPI enqueues `investigate_incident(incident_id, org_id)` (or executes with timeout/async polling).
3. Worker builds a deterministic **Evidence Package** (failed rules, recent observations, baseline stats, schema diffs, related incidents) with untrusted strings sanitized/delimited.
4. Worker calls `AIProvider.investigate(evidence)` and validates the JSON response against a strict Pydantic schema (`IncidentInvestigationReport`).
5. Result is stored in `incident_investigations` with provider metadata, model name, token/latency info, and status (`COMPLETED` / `FAILED`).

---

## 5. Deployment Architecture (Realistic for Student-Built MVP)

- **Local Development:** `docker-compose.yml` running 5 containers: `frontend` (Next.js), `api` (FastAPI/Uvicorn), `worker` (Celery Worker), `beat` (Celery Beat), `postgres` (PostgreSQL 16), and `redis` (Redis 7).
- **Production Cloud Deployment:**
  - **Frontend:** Vercel (Next.js native hosting, automatic preview & production builds).
  - **Backend API & Celery Worker/Beat:** Render, Railway, or Fly.io (containerized Docker services with private networking).
  - **Database:** Managed PostgreSQL (Neon, Supabase, or Render Managed Postgres with TLS required).
  - **Redis:** Managed Redis (Upstash or Render Redis).
  - **CSV Storage:** Local volume for single-instance MVP or Cloudflare R2 / S3-compatible bucket for stateless cloud containers.
