import re
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.ai_investigation.schemas import EvidencePackage
from app.modules.anomalies.detector import compute_baseline
from app.modules.anomalies.models import MetricObservation
from app.modules.datasets.models import MonitoredDataset, SchemaVersion
from app.modules.incidents.models import Incident
from app.modules.incidents.service import get_org_incident
from app.modules.rules.models import QualityCheckRun, RuleCheckStatus

_TAG_RE = re.compile(r"</?untrusted_evidence_json>", re.IGNORECASE)
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def sanitize_untrusted_text(value: str | None, max_len: int = 300) -> str:
    """Strip control characters and delimiter tags from untrusted dataset metadata."""
    if not value:
        return ""
    cleaned = _CTRL_RE.sub("", _TAG_RE.sub("", value))
    return cleaned[:max_len]


def build_evidence_package(db: Session, org_id: UUID, incident_id: UUID) -> EvidencePackage:
    """Assemble a sanitized, deterministic EvidencePackage for an incident."""
    incident = get_org_incident(db, org_id, incident_id)
    dataset = db.get(MonitoredDataset, incident.dataset_id)
    dataset_name = sanitize_untrusted_text(dataset.display_name if dataset else "unknown", 200)
    source_type = dataset.data_source.source_type if (dataset and dataset.data_source) else "UNKNOWN"

    failed_runs = list(
        db.scalars(
            select(QualityCheckRun)
            .where(
                QualityCheckRun.organization_id == org_id,
                QualityCheckRun.dataset_id == incident.dataset_id,
                QualityCheckRun.status == RuleCheckStatus.FAIL.value,
            )
            .order_by(QualityCheckRun.executed_at.desc())
            .limit(5)
        ).all()
    )
    failed_rules = [
        {
            "rule_id": str(r.rule_id),
            "measured_value": sanitize_untrusted_text(r.measured_value, 120),
            "expected_value": sanitize_untrusted_text(r.expected_value, 120),
            "executed_at": r.executed_at.isoformat(),
        }
        for r in failed_runs
    ]

    metric_name = incident.affected_metric or "row_count"
    obs_rows = list(
        db.scalars(
            select(MetricObservation)
            .where(
                MetricObservation.organization_id == org_id,
                MetricObservation.dataset_id == incident.dataset_id,
                MetricObservation.metric_name == metric_name,
            )
            .order_by(MetricObservation.observed_at.desc())
            .limit(15)
        ).all()
    )
    recent_observations = [
        {
            "metric_name": sanitize_untrusted_text(o.metric_name, 80),
            "column_name": sanitize_untrusted_text(o.column_name, 160),
            "value": o.metric_value,
            "observed_at": o.observed_at.isoformat(),
        }
        for o in obs_rows
    ]
    baseline = compute_baseline([o.metric_value for o in obs_rows]) if obs_rows else None
    baseline_summary = (
        {
            "count": baseline.count,
            "established": baseline.established,
            "mean": baseline.mean,
            "std": baseline.std,
            "median": baseline.median,
        }
        if baseline
        else None
    )

    schema_versions = list(
        db.scalars(
            select(SchemaVersion)
            .where(
                SchemaVersion.organization_id == org_id,
                SchemaVersion.dataset_id == incident.dataset_id,
                SchemaVersion.diff_from_previous.is_not(None),
            )
            .order_by(SchemaVersion.version_number.desc())
            .limit(3)
        ).all()
    )
    recent_schema_changes = [
        {
            "version_number": sv.version_number,
            "has_breaking_change": sv.has_breaking_change,
            "diff": sv.diff_from_previous,
        }
        for sv in schema_versions
    ]

    related = list(
        db.scalars(
            select(Incident)
            .where(
                Incident.organization_id == org_id,
                Incident.dataset_id == incident.dataset_id,
                Incident.id != incident.id,
            )
            .order_by(Incident.detected_at.desc())
            .limit(5)
        ).all()
    )
    related_incidents = [
        {
            "id": str(ri.id),
            "category": ri.category,
            "severity": ri.severity,
            "title": sanitize_untrusted_text(ri.title, 200),
            "status": ri.status,
        }
        for ri in related
    ]

    return EvidencePackage(
        incident_id=str(incident.id),
        category=incident.category,
        severity=incident.severity,
        title=sanitize_untrusted_text(incident.title, 200),
        description=sanitize_untrusted_text(incident.description, 400),
        affected_metric=sanitize_untrusted_text(incident.affected_metric, 120) or None,
        observed_value=sanitize_untrusted_text(incident.observed_value, 120) or None,
        expected_value=sanitize_untrusted_text(incident.expected_value, 120) or None,
        dataset_name=dataset_name,
        source_type=source_type,
        failed_rules=failed_rules,
        recent_observations=recent_observations,
        baseline_summary=baseline_summary,
        recent_schema_changes=recent_schema_changes,
        related_incidents=related_incidents,
    )
