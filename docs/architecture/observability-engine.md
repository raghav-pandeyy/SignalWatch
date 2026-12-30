# SignalWatch — Data Observability, Anomaly & Schema Drift Engine

## 1. Separation of Responsibilities

| Layer | Technology | Responsibility |
| :--- | :--- | :--- |
| **Profiling Engine** | SQL Pushdown (PG) / Chunked Pandas (CSV) | Compute dataset & column metrics without loading huge tables into RAM. |
| **Deterministic Rule Engine** | Pure Python + SQLAlchemy | Evaluate explicit user-defined rules (`PASS` / `FAIL` / `ERROR`). |
| **Baseline & Anomaly Engine** | NumPy / SciPy / Scikit-learn | Learn historical distributions & detect statistical deviations. |
| **Schema Drift Engine** | Pure Python Structural Diff | Compare schema snapshots and flag breaking changes. |
| **Incident Manager** | Deterministic Service + DB Locks | Deduplicate alerts, manage lifecycle, emit notifications. |

---

## 2. Data Discovery & Profiling Engine

### PostgreSQL Profiling Strategy (Memory-Safe)
- **Dataset-level:** Query `pg_stat_user_tables` (approximate fast row count / `pg_total_relation_size`) + exact `SELECT COUNT(*) FROM "schema"."table"` with a strict statement timeout (e.g., 15s). Freshness uses `MAX(updated_at_col)` if configured, or `pg_stat_user_tables.last_autovacuum`/`last_autoanalyze`/`n_tup_ins` metadata.
- **Column-level (Batched SQL Pushdown):** Instead of `SELECT *`, execute targeted aggregate SQL queries per batch of columns:
  - All types: `COUNT(*) - COUNT(col)` (null count), `COUNT(DISTINCT col)` (distinct count; for tables >1M rows, use `TABLESAMPLE SYSTEM (p)` or HyperLogLog/approx fallback).
  - Numeric columns (`int`, `float`, `numeric`): `MIN(col)`, `MAX(col)`, `AVG(col)`, `STDDEV_SAMP(col)`, `PERCENTILE_CONT(ARRAY[0.25, 0.5, 0.75]) WITHIN GROUP (ORDER BY col)`.
  - Categorical/Text columns: Top-K values via `GROUP BY col ORDER BY COUNT(*) DESC LIMIT 10`.
- **CSV Profiling Strategy:** Stream CSV in chunks (e.g., `chunksize=50_000`) or bounded Pandas DataFrame (max file size enforced at upload, e.g., 50 MB in MVP) to infer types (`numeric`, `datetime`, `boolean`, `categorical`, `text`) and compute identical column metrics.

---

## 3. Deterministic Data Quality Rule Engine

Modular registry pattern (`RuleEvaluator` ABC with `@register_rule("rule_type")`):

| Category | Rule Types | Configuration Example |
| :--- | :--- | :--- |
| **Completeness** | `null_count_max`, `null_pct_max`, `required_columns` | `{ "column": "email", "max_null_pct": 1.0 }` |
| **Uniqueness** | `unique_column`, `duplicate_row_max` | `{ "column": "order_id" }` |
| **Validity** | `numeric_range`, `accepted_values`, `regex_match`, `date_range` | `{ "column": "amount", "min": 0, "max": 100000 }` |
| **Freshness** | `max_age_minutes` | `{ "timestamp_column": "updated_at", "max_age_minutes": 120 }` |
| **Volume** | `row_count_min`, `row_count_max`, `row_count_pct_change` | `{ "min_rows": 1000, "max_rows": 500000 }` |
| **Schema** | `schema_drift_forbidden`, `expected_columns` | `{ "allow_additions": true, "allow_removals": false }` |

Every execution produces an immutable `quality_check_runs` record with `status` (`PASS`/`FAIL`/`ERROR`), `measured_value`, `expected_value`, and `metadata`.

---

## 4. Baseline & Anomaly Detection Engine

### Minimum Data Requirements
- Statistical anomaly detection is **disabled** until `count(observations) >= MIN_BASELINE_OBSERVATIONS` (default: `7` historical runs). Before that, the UI displays **"Baseline Not Established (N/7 observations)"**.

### Interpretable Statistical Methods
1. **Rolling Z-Score:**
   $$z = \frac{x_{\text{obs}} - \mu_{\text{window}}}{\sigma_{\text{window}}}$$
   Triggers when $|z| \ge 3.0$ (or `2.5` for `MEDIUM`, `3.5` for `HIGH`, `4.5` for `CRITICAL`). Handles $\sigma = 0$ safely (falls back to percentage/absolute change).
2. **Interquartile Range (IQR):**
   Robust to historical outliers. Flags values outside $[Q_1 - 1.5 \cdot \text{IQR}, Q_3 + 1.5 \cdot \text{IQR}]$.
3. **Percentage Deviation:**
   Flags when $|x_{\text{obs}} - \text{median}| / \max(\text{median}, 1) > \text{threshold}$.
4. **Isolation Forest (Optional / Multivariate):**
   Activated only when `N >= 30` observations exist and multi-metric joint anomaly detection is enabled (e.g., joint `[row_count, null_pct, mean_amount]`), using `scikit-learn` `IsolationForest(contamination=0.05, random_state=42)`.

### Evaluation Methodology
- Synthetic generator creates labeled datasets with normal noise + injected anomalies (sudden row drop, row spike, NULL surge, mean shift, gradual drift).
- Automated evaluation script computes **Precision**, **Recall**, and **False Positive Rate (FPR)** against ground-truth labels.

---

## 5. Schema Drift Detection & Incident Deduplication

- **Schema Drift:** Compares `current_columns` vs `latest_schema_version.columns_snapshot` to produce a structured diff: `added_columns`, `removed_columns`, `type_changes`, `nullable_changes`. Removals and incompatible type changes are marked `has_breaking_change = true`.
- **Incident Deduplication:** Each failure computes a deterministic `dedup_key` (e.g., `rule:{rule_id}` or `anomaly:{dataset_id}:{metric_name}:{column_name}` or `schema_drift:{dataset_id}`). A partial unique index on `(organization_id, dedup_key)` for `status IN ('OPEN', 'INVESTIGATING')` ensures repeated failing runs update `last_seen_at` / `evidence` on the existing incident instead of spamming duplicates.

---

## 6. Documented Overall Data Quality Score

Displayed on the dashboard (`0–100%`):
$$\text{Quality Score} = 100 \times \left( 0.60 \times \text{Rule Pass Rate} + 0.25 \times (1 - \text{Avg Null Rate}) + 0.15 \times \text{Freshness & Anomaly Health} \right)$$
Calculated deterministically from the latest run of each monitored dataset in the organization.
