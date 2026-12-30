# SignalWatch — Testing Strategy

Testing is continuous across all 10 stages. No stage is marked complete while critical tests fail.

---

## 1. Testing Pyramid & Tooling

| Layer | Tools | Scope |
| :--- | :--- | :--- |
| **Backend Unit** | `pytest` | Rule evaluators, statistical anomaly detectors, schema diffing, encryption helpers, evidence builder, Pydantic schemas. |
| **Backend Integration & API** | `pytest`, `httpx.AsyncClient` / `TestClient`, dedicated test PostgreSQL | FastAPI routes, RBAC enforcement, cross-org isolation, Alembic migrations, CSV upload, PG read-only profiling. |
| **Background Tasks** | `pytest` + Celery eager/worker tests + Redis | Task idempotency locks, retries, timeouts, monitoring run persistence. |
| **Frontend Unit & Component** | `Vitest`, `React Testing Library` | Forms (Zod validation), auth guards, rule builders, incident status transitions, chart rendering with mocked API. |
| **End-to-End (E2E)** | `Playwright` | Full user flows: Register -> Connect Source -> Profile -> Create Rule -> Trigger Monitoring -> Inspect Incident & AI Report. |
| **Security Tests** | `pytest` | Cross-tenant IDOR attempts, role escalation (`VIEWER` calling `POST /rules`), SSRF IP blocking, credential non-leakage, prompt injection resilience. |
| **ML / Anomaly Evaluation** | `pytest` + Synthetic Data Generator | Precision, Recall, False Positive Rate (FPR) across normal vs injected-anomaly datasets. |
| **AI Investigation Evaluation** | `pytest` + `MockAIProvider` + Rubric | Structured output validation, metric grounding check, timeout/malformed JSON recovery. |

---

## 2. Synthetic Data & Evaluation Datasets

A dedicated `scripts/seed_and_eval/` generator produces deterministic datasets:
- **Normal baseline series:** 30 days of stable daily row counts (~10,000 ± 300), ~0.5% nulls.
- **Injected anomalies:** Sudden drop (-80%), sudden spike (+300%), NULL surge (0.5% -> 25%), numeric mean shift, gradual drift, and schema drift (dropped column, type change).
- **Target Benchmarks:** Measured honestly in Stage 6 & Stage 8 and recorded in `docs/ai-evaluation/`.

---

## 3. Stage 0 Architecture Review Checklist

- [x] **Every core module has a clearly defined responsibility:** Auth, Sources, Datasets, Profiling, Rules, Anomalies, Schema Drift, Incidents, AI Investigation, Notifications, Dashboard.
- [x] **Monitoring engine separate from API layer:** Domain services + Celery workers execute monitoring independently of FastAPI HTTP handlers.
- [x] **Background processing properly designed:** Redis broker + Celery Worker + Celery Beat + `scheduled_jobs` tracking + idempotency locks.
- [x] **Historical observations stored:** Immutable `metric_observations`, `profiling_runs`, `quality_check_runs`, `schema_versions`.
- [x] **Tenant isolation enforced throughout:** `organization_id` on all tenant tables, verified in FastAPI dependencies and service queries.
- [x] **Source DB connections secure:** Fernet encryption, read-only transactions, statement timeouts, identifier quoting, SSRF checks.
- [x] **Anomaly detection testable independently:** Pure Python/NumPy/SciPy functions taking time-series arrays + returning structured detections.
- [x] **AI investigation separated from deterministic detection:** Advisory-only `AIProvider` consuming sanitized `EvidencePackage` after deterministic incident creation.
- [x] **Major failure scenarios addressed:** DB timeouts, oversized CSVs, insufficient baseline data, LLM timeouts/malformed JSON, duplicate alert storms.
- [x] **Deployment architecture realistic for student-built MVP:** Modular monolith + Docker Compose locally; Vercel + Render/Railway + Managed Postgres/Redis in cloud.
