# SignalWatch — Security Architecture

Security is enforced by design across authentication, multi-tenancy, external database connectivity, file uploads, AI inputs, and API infrastructure.

---

## 1. Authentication & Authorization (RBAC)

- **Password Hashing:** `Argon2id` (via `passlib` / `argon2-cffi`) with per-user salts.
- **Tokens:** Short-lived JWT Access Tokens (15–30 min, HS256/RS256) + HTTP-only `Secure`, `SameSite=Lax` Refresh Token cookies (7 days, hashed/revocable in DB or Redis).
- **Backend RBAC:** FastAPI dependency `require_role(Role.DATA_ENGINEER)` checks the user's `organization_memberships.role` for the active `organization_id` on every protected route. Frontend UI hiding is convenience only.

---

## 2. Multi-Tenant Organization Isolation

- Every tenant resource (`data_sources`, `monitored_datasets`, `quality_rules`, `incidents`, etc.) has a non-nullable `organization_id` foreign key.
- Service/Repository functions require `org_id: UUID` from the verified auth context—never trusting an `organization_id` passed in a request body without membership verification.
- Cross-org lookups return `404 Not Found` (or `403 Forbidden`) without leaking resource existence.

---

## 3. External PostgreSQL Connection Security

- **Credential Encryption at Rest:** Passwords are encrypted using `cryptography.fernet.Fernet` (AES-128-CBC + HMAC-SHA256) with a `CREDENTIALS_ENCRYPTION_KEY` from environment/secret manager. Encrypted blobs are never returned to the API response layer.
- **Read-Only Enforcement:** All external queries run inside `BEGIN READ ONLY` transactions with `SET LOCAL statement_timeout = '15000'` (15s) and `SET LOCAL lock_timeout = '3000'`.
- **SQL Injection & Identifier Safety:**
  - Users cannot execute arbitrary SQL.
  - Table/schema/column identifiers are validated against discovered metadata and quoted using `psycopg` `sql.Identifier(schema, table)` or SQLAlchemy `preparer.quote_identifier()`.
  - Values in rule filters use bound parameters only.
- **SSRF Protection:** Before connecting to a user-supplied host, resolve DNS and reject loopback (`127.0.0.0/8`, `::1`), link-local (`169.254.0.0/16` cloud metadata), and private RFC1918 ranges (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`) when `ALLOW_PRIVATE_NETWORK_SOURCES=false` (enforced in production).
- **TLS:** Support `sslmode=require` / `verify-full` for external PostgreSQL connections (defaulting to `require` in production).

---

## 4. File Upload Security (CSV)

- Strict extension (`.csv`) and MIME type check, plus max file size limit (e.g., 50 MB).
- Generated UUID filenames stored outside web-accessible roots (`uploads/<org_id>/<dataset_id>/<uuid>.csv`), preventing path traversal (`../`).
- CSV cells are never evaluated as formulas or HTML; frontend escapes all rendered values.

---

## 5. API, Secrets & Logging Security

- **Rate Limiting:** Redis-backed sliding-window rate limiter on `/auth/*` (strict, e.g., 10 req/min) and general `/api/v1/*` endpoints.
- **CORS:** Explicit allowlist of frontend origins (`FRONTEND_ORIGIN`), no wildcard `*` with credentials.
- **Secrets Management:** All secrets (`SECRET_KEY`, `CREDENTIALS_ENCRYPTION_KEY`, `GEMINI_API_KEY`, `DATABASE_URL`) injected via environment variables / cloud secret manager; `.env` is gitignored.
- **Structured Logging & Redaction:** JSON logs with `correlation_id`, `organization_id`, `user_id`. A logging filter redacts `password`, `token`, `secret`, `encrypted_credentials`, and `dsn` fields. Stack traces are never returned in API responses.
