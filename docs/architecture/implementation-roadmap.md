# SignalWatch — Repository Structure & Implementation Roadmap

## 1. Proposed Monorepo Structure

```text
SignalWatch/
├── README.md
├── docker-compose.yml
├── .env.example
├── .github/
│   └── workflows/
│       └── ci.yml
├── docs/
│   ├── requirements/
│   ├── architecture/
│   ├── decisions/
│   ├── api/
│   ├── testing/
│   ├── deployment/
│   └── ai-evaluation/
├── backend/
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── alembic/
│   │   └── versions/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/               # config, security, encryption, logging, db, celery_app
│   │   ├── modules/
│   │   │   ├── auth/           # users, orgs, memberships, RBAC
│   │   │   ├── sources/        # PG connector, SSRF guard, CSV upload/storage
│   │   │   ├── datasets/       # discovery, monitored_datasets
│   │   │   ├── profiling/      # SQL pushdown & CSV profiler
│   │   │   ├── rules/          # modular deterministic rule engine
│   │   │   ├── anomalies/      # baseline & statistical/ML detectors
│   │   │   ├── schema_drift/   # schema versioning & diff engine
│   │   │   ├── incidents/      # deduplication, lifecycle, comments
│   │   │   ├── ai_investigation/ # evidence builder, Gemini/OpenAI/Mock providers
│   │   │   ├── notifications/  # in-app notifications & channel interface
│   │   │   └── dashboard/      # KPI aggregations & trends
│   │   └── workers/            # Celery tasks & Beat schedule
│   └── tests/
│       ├── unit/
│       ├── integration/
│       ├── security/
│       └── evaluation/         # anomaly & AI evaluation suites
├── frontend/
│   ├── package.json
│   ├── tsconfig.json
│   ├── next.config.ts
│   ├── src/
│   │   ├── app/                # Next.js App Router pages
│   │   ├── components/         # shadcn/ui + domain components
│   │   ├── lib/                # API client, Zod schemas, auth helpers
│   │   └── hooks/
│   └── tests/                  # Vitest + Playwright E2E
└── scripts/
    └── seed_and_eval/          # Synthetic data generator & demo seeders
```

---

## 2. Implementation Roadmap (Stages 1–10)

| Stage | Focus | Key Dependencies | Completion Gate |
| :--- | :--- | :--- | :--- |
| **Stage 1** | Foundation, Docker, Auth, Orgs, RBAC, Next.js shell | Stage 0 approval | Register/login/org creation works; RBAC & isolation tests pass. |
| **Stage 2** | PostgreSQL & CSV Data Sources, Discovery | Stage 1 | Encrypted PG connection, read-only test, CSV upload, dataset selection pass tests. |
| **Stage 3** | Data Profiling Engine & Historical Profiles | Stage 2 | SQL pushdown & CSV profiling accurate; memory-safe; historical comparison works. |
| **Stage 4** | Deterministic Data Quality Rule Engine | Stage 3 | All 6 rule categories implemented, persisted, and tested on edge cases. |
| **Stage 5** | Celery Workers, Beat Scheduling & Job Tracking | Stage 4 | Periodic monitoring runs automatically with idempotency, retries & timeouts. |
| **Stage 6** | Baseline Monitoring & Anomaly Detection | Stage 5 | Z-score/IQR/% dev/Isolation Forest; synthetic precision/recall/FPR benchmarked. |
| **Stage 7** | Schema Drift Detection & Incident Management | Stage 5–6 | Schema diffs persisted; deduplicated incidents, lifecycle, comments & assignments work. |
| **Stage 8** | AI-Powered Incident Investigation | Stage 7 | Grounded structured reports via Gemini/OpenAI + Mock; injection & failure tests pass. |
| **Stage 9** | Dashboard, Analytics, In-App Notifications & Polish | Stage 7–8 | Real backend KPIs, Recharts trends, filters, notifications, E2E tests pass. |
| **Stage 10** | Security Hardening, CI/CD & Cloud Deployment | Stage 9 | Security audit, load/smoke tests, GitHub Actions CI, live cloud deployment verified. |
