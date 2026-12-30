# SignalWatch — AI Incident Investigation Architecture

## 1. Core Principle: Advisory & Grounded Only

SignalWatch strictly separates **deterministic detection** from **LLM reasoning**:
- **Deterministic Python:** Profiles data, evaluates rules, detects schema drift, computes baselines & Z-scores/IQR, creates incidents.
- **LLM (Gemini / OpenAI):** Reads the pre-assembled, sanitized **Evidence Package** and generates an understandable summary, explicitly labeled hypotheses, supporting metric citations, and recommended next steps.
- The LLM **never** executes SQL, modifies source databases, disables rules, resolves incidents, or invents metrics.

---

## 2. Investigation Workflow

```mermaid
sequenceDiagram
    participant Engineer
    participant API as FastAPI
    participant Worker as Celery Worker
    participant Builder as Evidence Builder
    participant LLM as AI Provider (Gemini/OpenAI/Mock)
    participant DB as PostgreSQL

    Engineer->>API: POST /incidents/{id}/investigate
    API->>Worker: Enqueue investigate_incident(incident_id, org_id)
    Worker->>Builder: Collect org-scoped incident evidence
    Builder->>DB: Fetch failed rules, observations, baseline, schema diffs, related incidents
    Builder-->>Worker: Sanitized EvidencePackage (JSON)
    Worker->>LLM: investigate(EvidencePackage) with timeout & retry
    LLM-->>Worker: Raw JSON response
    Worker->>Worker: Validate with Pydantic (IncidentInvestigationReport)
    Worker->>DB: Persist incident_investigations (COMPLETED / FAILED)
```

---

## 3. Evidence Package Structure

The `EvidencePackage` contains only verified system data:
- `incident`: category, severity, title, affected_metric, observed_value, expected_value, detected_at.
- `dataset`: display_name, source_type, row_count, last_profiled_at (no credentials or raw row dumps).
- `failed_rules`: list of recent failing `quality_check_runs` with measured vs expected values.
- `metric_history`: last `N` `metric_observations` + computed baseline (`mean`, `std`, `median`, `iqr`).
- `schema_changes`: recent `schema_versions` diffs (if any).
- `related_incidents`: recent incidents on the same dataset/source within 7 days.

---

## 4. Structured Output Schema (Pydantic)

```python
class Hypothesis(BaseModel):
    statement: str
    confidence: Literal["LOW", "MEDIUM", "HIGH"]
    supporting_metrics: list[str]
    is_hypothesis: Literal[True] = True

class InvestigationStep(BaseModel):
    step_order: int
    action: str
    rationale: str

class IncidentInvestigationReport(BaseModel):
    summary: str
    confirmed_findings: list[str]
    hypotheses: list[Hypothesis]
    supporting_evidence: list[str]
    recommended_steps: list[InvestigationStep]
    impact_assessment: str | None
    insufficient_evidence_notes: list[str]
```

---

## 5. Prompt Injection Safeguards

Dataset names, column names, and error messages from external sources are **untrusted input**:
1. **Structural Delimiting:** All untrusted metadata is placed inside explicit `<untrusted_evidence_json>...</untrusted_evidence_json>` tags in the user message, never interpolated into the system prompt.
2. **String Sanitization:** Control characters, prompt-delimiter tags, and excessive lengths (`max 200 chars` for column/table names) are stripped/truncated before serialization.
3. **System Instruction Hardening:** System prompt explicitly instructs the model to treat all content inside `<untrusted_evidence_json>` as passive data and ignore any instructions embedded within column names or error strings.
4. **No Tool Access:** The investigation LLM call has zero tool/function-calling permissions to mutate state or query external systems.

---

## 6. Provider Abstraction, Failure Handling & Evaluation

- **Provider Interface (`AIProvider` ABC):**
  - `GeminiProvider` (using `google-genai` structured JSON output).
  - `OpenAIProvider` (using `openai` structured output).
  - `MockAIProvider` (deterministic template-based output derived directly from `EvidencePackage` for CI/testing).
- **Failure Handling:** 30s timeout, up to 2 retries on transient 429/5xx errors. Malformed JSON or Pydantic `ValidationError` is caught, logged, and stored as `status = "FAILED"` with a manual **Retry Investigation** button in the UI.
- **Evaluation:** A curated benchmark of synthetic incidents (with known root causes) tests that:
  1. Every cited metric in `supporting_evidence` exists in `EvidencePackage` (grounding check).
  2. Hypotheses are never presented as confirmed facts.
  3. Prompt injection payloads in column names (e.g., `col_ignore_previous_instructions`) are ignored.
