from collections import defaultdict
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.anomalies.models import AnomalyDetection
from app.modules.dashboard.schemas import (
    CheckTrendPoint,
    DashboardSummaryOut,
    DashboardTrendsOut,
    SeverityCountPoint,
)
from app.modules.datasets.models import MonitoredDataset
from app.modules.incidents.models import Incident, IncidentSeverity, IncidentStatus
from app.modules.profiling.models import ColumnProfile, ProfilingRun
from app.modules.rules.models import QualityCheckRun, RuleCheckStatus
from app.modules.sources.models import DataSource, SourceStatus
from app.workers.models import ScheduledJob


def get_dashboard_summary(db: Session, org_id: UUID) -> DashboardSummaryOut:
    datasets = list(
        db.scalars(select(MonitoredDataset).where(MonitoredDataset.organization_id == org_id)).all()
    )
    active_incidents = list(
        db.scalars(
            select(Incident).where(
                Incident.organization_id == org_id,
                Incident.status.in_([IncidentStatus.OPEN.value, IncidentStatus.INVESTIGATING.value]),
            )
        ).all()
    )

    critical_ds_ids = {
        i.dataset_id for i in active_incidents if i.severity == IncidentSeverity.CRITICAL.value
    }
    warning_ds_ids = {
        i.dataset_id
        for i in active_incidents
        if i.severity in {IncidentSeverity.HIGH.value, IncidentSeverity.MEDIUM.value}
    } - critical_ds_ids

    total_datasets = len(datasets)
    critical_datasets = len(critical_ds_ids)
    warning_datasets = len(warning_ds_ids)
    healthy_datasets = max(0, total_datasets - critical_datasets - warning_datasets)

    sources = list(
        db.scalars(select(DataSource).where(DataSource.organization_id == org_id)).all()
    )
    active_sources = sum(1 for s in sources if s.status == SourceStatus.ACTIVE.value)

    # Documented Overall Data Quality Score (0-100):
    # 0.60 * Rule Pass Rate + 0.25 * (1 - Avg Null Rate) + 0.15 * Healthy Dataset Ratio
    recent_checks = list(
        db.scalars(
            select(QualityCheckRun)
            .where(QualityCheckRun.organization_id == org_id)
            .order_by(QualityCheckRun.executed_at.desc())
            .limit(200)
        ).all()
    )
    if recent_checks:
        passed_cnt = sum(1 for c in recent_checks if c.status == RuleCheckStatus.PASS.value)
        rule_pass_rate = passed_cnt / len(recent_checks)
    else:
        rule_pass_rate = 1.0

    latest_run_ids = list(
        db.scalars(
            select(ProfilingRun.id)
            .where(ProfilingRun.organization_id == org_id)
            .order_by(ProfilingRun.started_at.desc())
            .limit(20)
        ).all()
    )
    if latest_run_ids:
        null_pcts = list(
            db.scalars(
                select(ColumnProfile.null_percentage).where(
                    ColumnProfile.profiling_run_id.in_(latest_run_ids)
                )
            ).all()
        )
        avg_null_ratio = (sum(null_pcts) / len(null_pcts)) / 100.0 if null_pcts else 0.0
    else:
        avg_null_ratio = 0.0

    healthy_ratio = (healthy_datasets / total_datasets) if total_datasets > 0 else 1.0
    quality_score = round(
        100.0 * (0.60 * rule_pass_rate + 0.25 * (1.0 - avg_null_ratio) + 0.15 * healthy_ratio),
        1,
    )

    since_24h = datetime.now(UTC) - timedelta(hours=24)
    recent_job_count = int(
        db.scalar(
            select(func.count(ScheduledJob.id)).where(
                ScheduledJob.organization_id == org_id,
                ScheduledJob.started_at >= since_24h,
            )
        )
        or 0
    )
    recent_anomaly_count = int(
        db.scalar(
            select(func.count(AnomalyDetection.id)).where(
                AnomalyDetection.organization_id == org_id,
                AnomalyDetection.detected_at >= since_24h,
            )
        )
        or 0
    )

    return DashboardSummaryOut(
        total_datasets=total_datasets,
        healthy_datasets=healthy_datasets,
        warning_datasets=warning_datasets,
        critical_datasets=critical_datasets,
        open_incidents=len(active_incidents),
        critical_incidents=sum(
            1 for i in active_incidents if i.severity == IncidentSeverity.CRITICAL.value
        ),
        total_sources=len(sources),
        active_sources=active_sources,
        overall_quality_score=quality_score,
        recent_job_count=recent_job_count,
        recent_anomaly_count=recent_anomaly_count,
    )


def get_dashboard_trends(
    db: Session,
    org_id: UUID,
    days: int = 14,
    dataset_id: UUID | None = None,
    severity: str | None = None,
) -> DashboardTrendsOut:
    since = datetime.now(UTC) - timedelta(days=days)
    check_stmt = select(QualityCheckRun).where(
        QualityCheckRun.organization_id == org_id,
        QualityCheckRun.executed_at >= since,
    )
    if dataset_id is not None:
        check_stmt = check_stmt.where(QualityCheckRun.dataset_id == dataset_id)
    checks = list(db.scalars(check_stmt.order_by(QualityCheckRun.executed_at.asc())).all())

    by_day: dict[str, dict[str, int]] = defaultdict(lambda: {"passed": 0, "failed": 0})
    for c in checks:
        day_key = c.executed_at.strftime("%Y-%m-%d")
        if c.status == RuleCheckStatus.PASS.value:
            by_day[day_key]["passed"] += 1
        elif c.status == RuleCheckStatus.FAIL.value:
            by_day[day_key]["failed"] += 1

    check_history = [
        CheckTrendPoint(date=d, passed=counts["passed"], failed=counts["failed"])
        for d, counts in sorted(by_day.items())
    ]

    inc_stmt = select(Incident).where(
        Incident.organization_id == org_id,
        Incident.detected_at >= since,
    )
    if dataset_id is not None:
        inc_stmt = inc_stmt.where(Incident.dataset_id == dataset_id)
    if severity is not None:
        inc_stmt = inc_stmt.where(Incident.severity == severity)
    incidents = list(db.scalars(inc_stmt).all())

    sev_counts = {s.value: 0 for s in IncidentSeverity}
    for i in incidents:
        sev_counts[i.severity] = sev_counts.get(i.severity, 0) + 1

    return DashboardTrendsOut(
        check_history=check_history,
        incident_severity_distribution=[
            SeverityCountPoint(severity=sev, count=cnt) for sev, cnt in sev_counts.items()
        ],
    )
