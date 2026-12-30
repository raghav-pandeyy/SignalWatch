# SignalWatch — REST API Architecture

Base prefix: `/api/v1`  
Authentication: Bearer JWT (`Authorization: Bearer <access_token>`) + HTTP-only refresh cookie (or refresh endpoint).  
Headers: `X-Organization-ID: <uuid>` (when user belongs to multiple orgs; defaults to primary org), `X-Correlation-ID` (propagated & returned).

---

## 1. Standard Conventions

- **Pagination:** `?page=1&page_size=20` (max `100`), returning `{ items: [...], total: int, page: int, page_size: int, total_pages: int }`.
- **Filtering & Sorting:** Query params per resource (e.g., `?status=OPEN&severity=CRITICAL&sort=-detected_at`).
- **Standard Error Envelope:**
```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "message": "Dataset not found.",
    "correlation_id": "req_8f92a1..."
  }
}
```
- **HTTP Status Codes:** `200`, `201`, `204`, `400` (Validation/Domain error), `401` (Unauthenticated), `403` (Forbidden / Wrong Role / Cross-org), `404` (Not found in org), `409` (Conflict/Duplicate), `422` (Pydantic schema error), `429` (Rate limited), `500` (Internal error without stack trace).

---

## 2. Endpoints by Module

### A. Auth & Organizations (`/auth`, `/organizations`)
| Method | Route | Purpose | Role |
| :--- | :--- | :--- | :--- |
| `POST` | `/auth/register` | Register user & initial organization | Public |
| `POST` | `/auth/login` | Authenticate & issue JWT tokens | Public |
| `POST` | `/auth/refresh` | Refresh access token | Public (with refresh token) |
| `POST` | `/auth/logout` | Revoke refresh token | Authenticated |
| `GET` | `/auth/me` | Current user profile & memberships | Authenticated |
| `POST` | `/organizations` | Create new organization | Authenticated |
| `GET` | `/organizations/current` | Get active org details | `VIEWER+` |
| `GET` | `/organizations/members` | List org members | `ADMIN` |
| `POST` | `/organizations/members` | Invite/add member with role | `ADMIN` |
| `PATCH` | `/organizations/members/{user_id}` | Update member role | `ADMIN` |
| `DELETE` | `/organizations/members/{user_id}` | Remove member | `ADMIN` |

### B. Data Sources (`/sources`)
| Method | Route | Purpose | Role |
| :--- | :--- | :--- | :--- |
| `POST` | `/sources/postgres` | Register PostgreSQL source (encrypts creds) | `DATA_ENGINEER+` |
| `POST` | `/sources/postgres/test` | Test PostgreSQL connectivity (pre-save or saved) | `DATA_ENGINEER+` |
| `POST` | `/sources/csv` | Upload CSV file & create CSV source/dataset | `DATA_ENGINEER+` |
| `POST` | `/sources/{id}/csv/upload` | Re-upload new CSV version for comparison | `DATA_ENGINEER+` |
| `GET` | `/sources` | List org data sources (never returns passwords) | `VIEWER+` |
| `GET` | `/sources/{id}` | Get source metadata | `VIEWER+` |
| `PATCH` | `/sources/{id}` | Update source config / enable-disable | `DATA_ENGINEER+` |
| `DELETE` | `/sources/{id}` | Disable/delete source | `ADMIN` |
| `POST` | `/sources/{id}/discover` | Discover schemas & tables on source | `DATA_ENGINEER+` |

### C. Datasets (`/datasets`)
| Method | Route | Purpose | Role |
| :--- | :--- | :--- | :--- |
| `POST` | `/datasets` | Select/register discovered table for monitoring | `DATA_ENGINEER+` |
| `GET` | `/datasets` | List monitored datasets (paginated, filterable) | `VIEWER+` |
| `GET` | `/datasets/{id}` | Get dataset details & latest health | `VIEWER+` |
| `PATCH` | `/datasets/{id}` | Update monitoring interval / enabled status | `DATA_ENGINEER+` |
| `GET` | `/datasets/{id}/schema` | Get latest schema version | `VIEWER+` |
| `GET` | `/datasets/{id}/schema/history` | List schema versions & diffs | `VIEWER+` |
| `GET` | `/datasets/{id}/profiles` | List historical profiling runs | `VIEWER+` |
| `GET` | `/datasets/{id}/profiles/{run_id}` | Get full column-level profile for a run | `VIEWER+` |
| `POST` | `/datasets/{id}/profile` | Trigger manual profiling job | `DATA_ENGINEER+` |

### D. Quality Rules (`/rules`)
| Method | Route | Purpose | Role |
| :--- | :--- | :--- | :--- |
| `POST` | `/rules` | Create data quality rule | `DATA_ENGINEER+` |
| `GET` | `/rules` | List rules (filter by dataset, type, enabled) | `VIEWER+` |
| `GET` | `/rules/{id}` | Get rule details | `VIEWER+` |
| `PATCH` | `/rules/{id}` | Update rule config / severity / enabled | `DATA_ENGINEER+` |
| `DELETE` | `/rules/{id}` | Delete rule | `DATA_ENGINEER+` |
| `POST` | `/rules/{id}/execute` | Execute rule immediately | `DATA_ENGINEER+` |
| `GET` | `/rules/{id}/runs` | Get rule execution history | `VIEWER+` |

### E. Monitoring & Anomalies (`/monitoring`, `/anomalies`)
| Method | Route | Purpose | Role |
| :--- | :--- | :--- | :--- |
| `POST` | `/monitoring/datasets/{id}/run` | Trigger full monitoring pipeline for dataset | `DATA_ENGINEER+` |
| `GET` | `/monitoring/runs` | List scheduled/manual job execution history | `VIEWER+` |
| `GET` | `/monitoring/datasets/{id}/metrics` | Query historical `metric_observations` | `VIEWER+` |
| `GET` | `/anomalies` | List detected anomalies (filterable) | `VIEWER+` |
| `GET` | `/anomalies/{id}` | Get anomaly details + baseline evidence | `VIEWER+` |

### F. Incidents & AI Investigation (`/incidents`)
| Method | Route | Purpose | Role |
| :--- | :--- | :--- | :--- |
| `GET` | `/incidents` | List incidents (filter by status, severity, dataset) | `VIEWER+` |
| `GET` | `/incidents/{id}` | Get incident details, evidence, comments, investigations | `VIEWER+` |
| `PATCH` | `/incidents/{id}/status` | Transition status (`OPEN`/`INVESTIGATING`/`RESOLVED`/`IGNORED`) | `DATA_ENGINEER+` |
| `POST` | `/incidents/{id}/assign` | Assign incident to org user | `DATA_ENGINEER+` |
| `POST` | `/incidents/{id}/comments` | Add investigation comment | `DATA_ENGINEER+` |
| `POST` | `/incidents/{id}/investigate` | Trigger AI incident investigation | `DATA_ENGINEER+` |
| `GET` | `/incidents/{id}/investigations` | List AI investigation history for incident | `VIEWER+` |

### G. Dashboard & Notifications (`/dashboard`, `/notifications`)
| Method | Route | Purpose | Role |
| :--- | :--- | :--- | :--- |
| `GET` | `/dashboard/summary` | Overall KPIs, quality score, source health | `VIEWER+` |
| `GET` | `/dashboard/trends` | Time-series trends (row count, null %, pass/fail, anomalies) | `VIEWER+` |
| `GET` | `/notifications` | List user/org in-app notifications | `VIEWER+` |
| `PATCH` | `/notifications/{id}/read` | Mark notification read | `VIEWER+` |
| `POST` | `/notifications/read-all` | Mark all notifications read | `VIEWER+` |

### H. Health (`/health`)
- `GET /health`: Returns API, PostgreSQL, and Redis connectivity status (unauthenticated, no sensitive details).
