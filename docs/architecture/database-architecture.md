# SignalWatch — Database Architecture

## 1. Design Principles

- **Normalized PostgreSQL 16 Schema:** UUID primary keys (`uuid_generate_v4()` or Python `uuid4`), explicit foreign keys, `TIMESTAMPTZ` timestamps (`created_at`, `updated_at`).
- **Strict Tenant Isolation:** Every tenant-owned table carries `organization_id` (or joins deterministically to an org-scoped parent with `organization_id` denormalized where indexed queries need fast filtering).
- **Immutable History:** `profiling_runs`, `column_profiles`, `quality_check_runs`, `metric_observations`, `anomaly_detections`, `schema_versions`, and `incident_investigations` are append-only historical records. Configurations (`quality_rules`, `monitored_datasets`) are separated from execution results.
- **No Separate TSDB in MVP:** `metric_observations` uses composite B-tree indexes `(organization_id, dataset_id, metric_name, observed_at DESC)` for fast time-range queries.

---

## 2. Entity Relationship Diagram (Mermaid)

```mermaid
erDiagram
    organizations ||--o{ organization_memberships : has
    users ||--o{ organization_memberships : belongs_to
    organizations ||--o{ data_sources : owns
    organizations ||--o{ monitored_datasets : owns
    data_sources ||--o{ monitored_datasets : provides

    monitored_datasets ||--o{ schema_versions : versions
    monitored_datasets ||--o{ profiling_runs : profiled_by
    profiling_runs ||--o{ column_profiles : contains

    monitored_datasets ||--o{ quality_rules : governed_by
    quality_rules ||--o{ quality_check_runs : executes
    monitored_datasets ||--o{ metric_observations : emits
    monitored_datasets ||--o{ anomaly_detections : flags

    organizations ||--o{ incidents : tracks
    monitored_datasets ||--o{ incidents : affects
    incidents ||--o{ incident_comments : has
    incidents ||--o{ incident_assignments : assigned_to
    incidents ||--o{ incident_investigations : analyzed_by

    organizations ||--o{ notifications : sends
    organizations ||--o{ audit_events : logs
    monitored_datasets ||--o{ scheduled_jobs : schedules

    organizations {
        uuid id PK
        string name
        string slug UK
        timestamptz created_at
    }
    users {
        uuid id PK
        string email UK
        string password_hash
        string full_name
        boolean is_active
        timestamptz created_at
    }
    organization_memberships {
        uuid id PK
        uuid organization_id FK
        uuid user_id FK
        string role
        timestamptz created_at
    }
    data_sources {
        uuid id PK
        uuid organization_id FK
        string name
        string source_type
        jsonb connection_config
        text encrypted_credentials
        string status
        timestamptz last_tested_at
        timestamptz created_at
    }
    monitored_datasets {
        uuid id PK
        uuid organization_id FK
        uuid data_source_id FK
        string schema_name
        string table_name
        string display_name
        boolean monitoring_enabled
        int check_interval_minutes
        string health_status
        timestamptz last_profiled_at
        timestamptz created_at
    }
    schema_versions {
        uuid id PK
        uuid organization_id FK
        uuid dataset_id FK
        int version_number
        jsonb columns_snapshot
        jsonb diff_from_previous
        boolean has_breaking_change
        timestamptz detected_at
    }
    profiling_runs {
        uuid id PK
        uuid organization_id FK
        uuid dataset_id FK
        string status
        bigint row_count
        int column_count
        bigint size_bytes
        timestamptz source_updated_at
        timestamptz started_at
        timestamptz completed_at
        text error_message
    }
    column_profiles {
        uuid id PK
        uuid profiling_run_id FK
        string column_name
        string inferred_type
        string native_type
        bigint null_count
        float null_percentage
        bigint distinct_count
        float duplicate_percentage
        jsonb numeric_stats
        jsonb top_values
    }
    quality_rules {
        uuid id PK
        uuid organization_id FK
        uuid dataset_id FK
        string name
        text description
        string column_name
        string rule_type
        jsonb config
        string severity
        boolean is_enabled
        int frequency_minutes
        timestamptz created_at
    }
    quality_check_runs {
        uuid id PK
        uuid organization_id FK
        uuid rule_id FK
        uuid dataset_id FK
        string status
        string measured_value
        string expected_value
        jsonb metadata
        text error_message
        timestamptz executed_at
    }
    metric_observations {
        uuid id PK
        uuid organization_id FK
        uuid dataset_id FK
        string metric_name
        string column_name
        float metric_value
        timestamptz observed_at
    }
    anomaly_detections {
        uuid id PK
        uuid organization_id FK
        uuid dataset_id FK
        string metric_name
        string column_name
        float observed_value
        float expected_baseline
        float deviation_score
        string detection_method
        string severity
        jsonb supporting_evidence
        timestamptz detected_at
    }
    incidents {
        uuid id PK
        uuid organization_id FK
        uuid dataset_id FK
        uuid data_source_id FK
        string dedup_key
        string category
        string severity
        string status
        string title
        text description
        string affected_metric
        string observed_value
        string expected_value
        jsonb evidence
        text resolution_notes
        timestamptz detected_at
        timestamptz resolved_at
    }
    incident_comments {
        uuid id PK
        uuid incident_id FK
        uuid user_id FK
        text body
        timestamptz created_at
    }
    incident_assignments {
        uuid id PK
        uuid incident_id FK
        uuid assigned_to_user_id FK
        uuid assigned_by_user_id FK
        timestamptz assigned_at
    }
    incident_investigations {
        uuid id PK
        uuid organization_id FK
        uuid incident_id FK
        string provider
        string model_name
        string status
        jsonb evidence_package
        jsonb structured_report
        text error_message
        timestamptz created_at
    }
    notifications {
        uuid id PK
        uuid organization_id FK
        uuid user_id FK
        uuid incident_id FK
        string channel
        string severity
        string title
        text message
        boolean is_read
        timestamptz created_at
    }
    audit_events {
        uuid id PK
        uuid organization_id FK
        uuid user_id FK
        string action
        string resource_type
        uuid resource_id
        jsonb details
        timestamptz created_at
    }
    scheduled_jobs {
        uuid id PK
        uuid organization_id FK
        uuid dataset_id FK
        string job_type
        string celery_task_id
        string status
        int attempt_count
        timestamptz started_at
        timestamptz finished_at
        text error_message
    }
```

---

## 3. Key Constraints & Indexing Strategy

1. **Unique Constraints:**
   - `users.email` (case-insensitive unique index on `LOWER(email)`).
   - `organizations.slug`.
   - `organization_memberships(organization_id, user_id)`.
   - `monitored_datasets(data_source_id, schema_name, table_name)` (for PG) / unique upload identifier for CSV.
   - `schema_versions(dataset_id, version_number)`.
   - Partial unique index on `incidents(organization_id, dedup_key)` WHERE `status IN ('OPEN', 'INVESTIGATING')` — guarantees atomic deduplication at the DB level!
2. **Performance Indexes:**
   - `metric_observations(organization_id, dataset_id, metric_name, column_name, observed_at DESC)` for fast baseline windows and trend charts.
   - `quality_check_runs(organization_id, dataset_id, executed_at DESC)`.
   - `anomaly_detections(organization_id, dataset_id, detected_at DESC)`.
   - `incidents(organization_id, status, severity, detected_at DESC)`.
   - `notifications(organization_id, user_id, is_read, created_at DESC)`.
   - `audit_events(organization_id, created_at DESC)`.

---

## 4. Organization Isolation & Data Retention

- **Application-Layer Scoping:** Every repository/service method requires `organization_id: UUID` extracted from the authenticated user's active organization context and membership check. No endpoint accepts an unscoped resource ID without `WHERE organization_id = :org_id`.
- **Retention Strategy (Configurable):**
  - `metric_observations` & `quality_check_runs`: Retain 90–180 days of granular observations in MVP (future: daily rollup aggregation).
  - `profiling_runs` & `column_profiles`: Retain all runs or prune >180 days via scheduled cleanup job.
  - `incidents` & `audit_events`: Retained indefinitely for compliance and historical analytics.
