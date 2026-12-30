# SignalWatch — Product Requirements Document (PRD)

## 1. Problem Statement

Modern organizations rely on databases, ETL/ELT pipelines, scheduled data jobs, and analytics warehouses to power dashboards, billing, ML models, and executive reporting. When data breaks silently—such as a column suddenly filling with `NULL`s, a pipeline stalling, row counts dropping by 80%, unexpected schema changes occurring, or duplicate records appearing—teams often discover the failure days later from angry stakeholders rather than automated systems.

**SignalWatch** is an AI-powered data observability, quality monitoring, and incident investigation platform. It continuously profiles datasets, executes deterministic data quality rules, establishes historical baselines, detects statistical anomalies and schema drift, groups violations into actionable incidents, and uses an LLM strictly as an *advisory investigator* grounded in real system evidence.

**Core Engineering Principle:** Deterministic Python code and statistical methods perform 100% of validation, profiling, and anomaly detection. AI (LLMs) interprets collected evidence to explain incidents and suggest investigation steps—never inventing metrics or declaring data healthy/unhealthy on its own.

---

## 2. Target Users & Personas

SignalWatch is designed for multi-tenant B2B teams (SMBs and mid-market data teams):

| Persona | Primary Goals | Role in SignalWatch |
| :--- | :--- | :--- |
| **Data / Analytics Engineer** | Connect databases/CSVs, define quality rules, investigate pipeline breaks and schema drift. | `DATA_ENGINEER` |
| **Backend Engineer / DBA** | Ensure read-only, safe database connectivity; inspect schema drift and query impact. | `DATA_ENGINEER` / `ADMIN` |
| **Engineering / Data Lead** | Manage organization users, data sources, incident SLAs, and overall data health. | `ADMIN` |
| **Data Analyst / Stakeholder** | View data quality scores, dataset freshness, and open incidents before trusting reports. | `VIEWER` |

---

## 3. Main User Journeys

1. **Onboarding & Organization Setup:** User registers, creates an organization (becoming `ADMIN`), and invites team members with `DATA_ENGINEER` or `VIEWER` roles.
2. **Connecting a Data Source:** A `DATA_ENGINEER` registers a PostgreSQL database (read-only credentials) and tests connectivity, or uploads a CSV file.
3. **Dataset Discovery & Profiling:** SignalWatch discovers schemas/tables (or parses CSV columns), infers types, and runs an initial profiling job to compute row counts, null rates, distinct counts, and numeric/categorical distributions.
4. **Configuring Quality Rules:** The engineer creates deterministic checks (Completeness, Uniqueness, Validity, Freshness, Volume, Schema Consistency) with severity levels (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`) and schedules.
5. **Automated Monitoring & Anomaly Detection:** Celery Beat triggers periodic profiling and rule runs. Once sufficient historical observations exist, the anomaly engine computes baselines (Z-score, IQR, rolling mean/std, % deviation) and flags unexpected shifts.
6. **Schema Drift & Incident Triage:** When a rule fails, an anomaly triggers, or a breaking schema change occurs, SignalWatch creates (or deduplicates into) an Incident and dispatches an in-app notification.
7. **AI-Powered Incident Investigation:** An engineer opens the Incident Details page and clicks **Investigate with AI**. SignalWatch packages failed rules, metric history, schema diffs, and related incidents into a sanitized evidence payload and generates a structured report: summary, hypotheses (explicitly labeled), supporting evidence, recommended steps, and metadata-supported impact assessment.
8. **Resolution & Trend Review:** The engineer assigns the incident, adds comments, marks it `RESOLVED` with resolution notes, and tracks long-term data quality scores on the central dashboard.

---

## 4. Functional Requirements

### Module A: Authentication & Organization Management
- Email/password registration and login with secure password hashing (Argon2/bcrypt) and JWT access + refresh tokens.
- Multi-tenant organization creation, membership management, and backend-enforced RBAC (`ADMIN`, `DATA_ENGINEER`, `VIEWER`).
- Strict tenant isolation: every organization-owned resource is scoped by `organization_id` verified server-side.

### Module B: Data Source Management
- **PostgreSQL:** Register host, port, database, username, password, SSL mode; test connectivity; discover schemas/tables; refresh metadata; enable/disable monitoring. Encrypted credentials at rest; never returned to frontend; read-only transactions; query timeouts; SSRF protection; safe identifier quoting.
- **CSV Upload:** Validate extension/MIME/size; parse safely; infer column types; store securely; support re-uploading new versions to compare quality over time.

### Module C: Dataset Discovery & Profiling
- Dataset-level stats: row count, column count, size (where available), last observed update time, schema metadata, freshness.
- Column-level stats: inferred type, NULL count & %, distinct count, duplicate stats, min/max, mean/std, median/percentiles (numeric), top categorical values.
- Memory-safe SQL aggregation/sampling for large PostgreSQL tables and chunked processing for CSVs.
- Historical persistence of every profiling run.

### Module D: Data Quality Rule Engine
- Modular deterministic rules across 6 categories: Completeness, Uniqueness, Validity, Freshness, Volume, Schema Consistency.
- Configurable thresholds, severity, enabled flag, and execution frequency.
- Immutable `quality_check_runs` recording `PASS`/`FAIL`/`ERROR`, measured value, expected threshold, metadata, and timestamp.

### Module E & F: Baseline Monitoring & Anomaly Detection
- Historical baselines for row counts, NULL %, numeric distributions, freshness, and schema.
- Minimum observation threshold (e.g., `N >= 7` runs) before statistical anomaly detection activates; explicit "Baseline Not Established" state prior to threshold.
- Interpretable detectors: Z-score, rolling mean/std, IQR, percentage deviation, and optional Isolation Forest for multi-feature/large-history cases.
- Synthetic evaluation suite measuring precision, recall, and false-positive rate.

### Module G: Schema Drift Detection
- Versioned snapshots of dataset schemas.
- Diff engine detecting added columns, removed columns, data type changes, and nullable changes.
- Visual side-by-side schema comparison and incident generation on configured drift rules.

### Module H: Incident Management
- Lifecycle statuses: `OPEN`, `INVESTIGATING`, `RESOLVED`, `IGNORED`.
- Severities: `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`.
- Deduplication/grouping by `(organization_id, dataset_id, source_rule_or_metric_key)` for active unresolved incidents.
- Assignment, threaded comments, resolution notes, audit history, filtering, and analytics.

### Module I: AI-Powered Incident Investigation
- Evidence package builder aggregating deterministic facts only.
- Provider abstraction supporting Gemini, OpenAI, and a deterministic Mock provider.
- Pydantic-validated structured output: `summary`, `hypotheses`, `supporting_evidence`, `recommended_steps`, `impact_assessment`.
- Prompt injection defenses (untrusted data delimiters, strict system instructions, no tool/DB execution).
- Retry handling, timeout protection, and investigation history persistence.

### Module J & K: Dashboard, Analytics & Notifications
- Real-time backend-driven KPIs: monitored datasets, healthy/warning/critical counts, open/critical incidents, documented overall data quality score, data source health.
- Recharts visualizations: row-count trends, NULL % trends, check pass/fail history, anomaly frequency, incident severity distribution.
- In-app notifications configurable by severity/category, with deduplication for unresolved incidents; extensible channel interface for future Email/Slack/Webhooks.

---

## 5. Non-Functional Requirements

- **Security:** Backend RBAC, tenant isolation, encrypted credentials, SSRF/SQLi/CSV-injection/prompt-injection protections, rate limiting, no sensitive data in logs.
- **Reliability:** Idempotent Celery tasks, retry limits with exponential backoff, query timeouts, graceful degradation if AI provider is unavailable.
- **Performance:** SQL pushdown profiling for PostgreSQL, indexed time-series observation queries, paginated APIs.
- **Maintainability:** Modular monolith architecture, strict TypeScript, Pydantic schemas, Alembic migrations, >80% critical-path test coverage.

---

## 6. MVP Scope vs. Deferred Features

### Included in MVP (Stages 1–10)
- Multi-tenant auth & RBAC (`ADMIN`, `DATA_ENGINEER`, `VIEWER`).
- PostgreSQL (read-only) and CSV data sources.
- Automated profiling, 6 deterministic rule categories, statistical anomaly detection, schema drift.
- Incident lifecycle with deduplication, AI investigation (Gemini/OpenAI + Mock), central dashboard, in-app notifications, Docker + CI/CD + cloud deployment.

### Explicitly Deferred to Post-MVP
- Additional connectors (Snowflake, BigQuery, Redshift, S3 Parquet, Kafka).
- Column-level lineage graphs across upstream/downstream tables.
- External notification delivery (Slack bot, PagerDuty, SMTP email, outbound webhooks).
- Custom user-written Python/SQL rule sandboxes.
- SSO / SAML / OAuth2 enterprise identity providers.

---

## 7. Assumptions & Success Criteria

### Assumptions
- Monitored PostgreSQL instances allow TCP connectivity from the SignalWatch worker (with TLS in production) and provide a read-only user.
- Users understand basic SQL/tabular concepts (schemas, tables, columns, nullability).
- A single modular monolith + Celery worker scales sufficiently for portfolio/SMB workloads.

### Success Criteria
- Zero cross-organization data leaks in security tests.
- 100% deterministic rule evaluation; AI never alters DBs or fabricates metrics.
- Anomaly detection evaluation achieves high recall and low false-positive rate on synthetic benchmarks.
- All 10 stages pass automated unit, integration, API, E2E, and deployment smoke tests.
