# Architecture Decision Records (ADRs)

## ADR-001: Modular Monolith with Celery Worker over Microservices
- **Status:** Accepted
- **Context:** SignalWatch has distinct domains (Auth, Profiling, Rules, Anomalies, Incidents, AI), and heavy/scheduled tasks must not block HTTP requests.
- **Decision:** Build a single FastAPI modular monolith with strict internal package boundaries (`app/modules/<domain>`) sharing one PostgreSQL database, paired with a separate Celery worker/beat process communicating via Redis.
- **Alternatives Considered:** Separate microservices for Profiling, Rules, and AI. Rejected due to distributed transaction complexity, deployment overhead, and unnecessary latency for a portfolio/SMB MVP.
- **Consequences:** Simple local Docker Compose, shared SQLAlchemy models/migrations, easy future extraction of any module if scale demands it.

## ADR-002: PostgreSQL for Both Application Metadata and Metric Observations
- **Status:** Accepted
- **Context:** SignalWatch stores relational metadata (users, rules, incidents) and time-series monitoring observations (`metric_observations`, `profiling_runs`).
- **Decision:** Store `metric_observations` in PostgreSQL with composite indexes `(organization_id, dataset_id, metric_name, column_name, observed_at DESC)`.
- **Alternatives Considered:** Adding TimescaleDB, InfluxDB, or ClickHouse in the MVP. Rejected to avoid operational complexity in MVP deployment.
- **Consequences:** Single backup/migration lifecycle; sufficient for tens of millions of observations with proper indexing and retention policies.

## ADR-003: Interpretable Statistical Anomaly Detection Before Complex ML
- **Status:** Accepted
- **Context:** Data engineers need to understand *why* an anomaly fired.
- **Decision:** Use Rolling Z-Score, IQR, and Percentage Deviation as primary detectors (requiring `N >= 7` observations), with `scikit-learn` Isolation Forest as an optional multivariate detector when `N >= 30`.
- **Alternatives Considered:** Deep learning / LSTM forecasting. Rejected as overkill, opaque, and data-hungry for SMB monitoring tables.
- **Consequences:** Fast execution, explainable `expected_baseline` and `deviation_score` values, easy unit testing.

## ADR-004: Advisory-Only AI Investigation with Provider Abstraction & Mock Provider
- **Status:** Accepted
- **Context:** LLMs can hallucinate or be manipulated via prompt injection in dataset metadata.
- **Decision:** Restrict AI to post-incident advisory explanation using a sanitized `EvidencePackage` and Pydantic-validated JSON output (`AIProvider` ABC for Gemini, OpenAI, and `MockAIProvider`).
- **Alternatives Considered:** Agentic LLM with SQL execution tools. Rejected due to security risks (SQLi/data exfiltration) and non-determinism.
- **Consequences:** Deterministic monitoring reliability, testable AI layer in CI without API keys, zero risk of LLM mutating data.

## ADR-005: Application-Level Tenant Isolation + Fernet Credential Encryption
- **Status:** Accepted
- **Context:** Multiple organizations share one PostgreSQL database and register external database credentials.
- **Decision:** Enforce `organization_id` scoping in every FastAPI dependency and repository query, and encrypt external DB passwords with `cryptography.fernet.Fernet`.
- **Alternatives Considered:** Separate DB schemas per tenant or AWS KMS envelope encryption. Schema-per-tenant complicates Alembic migrations; KMS adds cloud lock-in for local dev. Fernet is clean, standard, and upgradeable to KMS later.
