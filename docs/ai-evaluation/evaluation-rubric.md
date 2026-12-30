# SignalWatch — Anomaly & AI Evaluation Rubric

## 1. Anomaly Detection Evaluation (`tests/evaluation/test_anomaly_evaluation.py`)

- **Dataset:** 30 synthetic normal observations (`N(10000, 250^2)`) + 9 injected anomalies (sudden row drops `-80%`/`-50%`, sudden row spikes `+100%`/`+50%`, NULL surges `0.5% -> 10%/25%`, numeric mean shifts, and zero-variance jump `0% -> 15%`), plus 40-sample multivariate Isolation Forest benchmark (`N >= 30`) and insufficient-baseline guard (`N < 7`).
- **Observed Thresholds Enforced in CI:**
  - `Precision >= 0.88`
  - `Recall == 1.0`
  - `False Positive Rate (FPR) <= 0.05`

## 2. AI Investigation Evaluation (`tests/evaluation/test_ai_investigation.py`)

| Criterion | Verification Method |
| :--- | :--- |
| **Factual Grounding** | `MockAIProvider` summary and `supporting_evidence` must reference actual `observed_value` / `expected_value` from `EvidencePackage`. |
| **Hypothesis Labeling** | Every root-cause statement in `hypotheses` must enforce `is_hypothesis: true` (validated by Pydantic). |
| **Insufficient Evidence Honesty** | Empty observation/rule/schema packages populate `insufficient_evidence_notes`. |
| **Prompt Injection Defense** | `sanitize_untrusted_text` strips `</untrusted_evidence_json>` and control characters; untrusted metadata is isolated inside `<untrusted_evidence_json>`. |
| **Failure Resilience** | Malformed JSON and `httpx.ReadTimeout` persist `status="FAILED"` without crashing monitoring or incident workflows. |
