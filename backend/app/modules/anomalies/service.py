from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.anomalies.detector import compute_baseline, detect_univariate_anomaly
from app.modules.anomalies.models import AnomalyDetection, MetricObservation
from app.modules.anomalies.schemas import BaselineSummaryOut, DatasetMetricsResponse
from app.modules.datasets.service import get_org_dataset
from app.modules.profiling.models import ProfilingRun


def _get_recent_metric_history(
    db: Session,
    org_id: UUID,
    dataset_id: UUID,
    metric_name: str,
    column_name: str,
    limit: int = 30,
) -> list[float]:
    rows = list(
        db.scalars(
            select(MetricObservation.metric_value)
            .where(
                MetricObservation.organization_id == org_id,
                MetricObservation.dataset_id == dataset_id,
                MetricObservation.metric_name == metric_name,
                MetricObservation.column_name == column_name,
            )
            .order_by(MetricObservation.observed_at.desc())
            .limit(limit)
        ).all()
    )
    rows.reverse()
    return rows


def record_observations_and_detect_anomalies(
    db: Session, org_id: UUID, dataset_id: UUID, profiling_run: ProfilingRun
) -> list[AnomalyDetection]:
    """Emit MetricObservations from a ProfilingRun and run statistical anomaly detection."""
    candidates: list[tuple[str, str, float]] = [
        ("row_count", "__dataset__", float(profiling_run.row_count))
    ]
    for col in profiling_run.column_profiles:
        candidates.append(("null_percentage", col.column_name, float(col.null_percentage)))
        if col.numeric_stats and "mean" in col.numeric_stats and col.numeric_stats["mean"] is not None:
            candidates.append(("column_mean", col.column_name, float(col.numeric_stats["mean"])))

    detected: list[AnomalyDetection] = []
    for metric_name, col_name, value in candidates:
        history = _get_recent_metric_history(db, org_id, dataset_id, metric_name, col_name)
        result = detect_univariate_anomaly(metric_name, value, history)

        db.add(
            MetricObservation(
                organization_id=org_id,
                dataset_id=dataset_id,
                metric_name=metric_name,
                column_name=col_name,
                metric_value=value,
            )
        )

        if result.is_anomaly:
            anom = AnomalyDetection(
                organization_id=org_id,
                dataset_id=dataset_id,
                metric_name=metric_name,
                column_name=col_name,
                observed_value=result.observed_value,
                expected_baseline=result.expected_baseline,
                deviation_score=result.deviation_score,
                detection_method=result.detection_method,
                severity=result.severity,
                supporting_evidence=result.supporting_evidence,
            )
            db.add(anom)
            detected.append(anom)

    db.commit()
    for a in detected:
        db.refresh(a)
    return detected


def list_org_anomalies(
    db: Session,
    org_id: UUID,
    dataset_id: UUID | None = None,
    severity: str | None = None,
) -> list[AnomalyDetection]:
    stmt = select(AnomalyDetection).where(AnomalyDetection.organization_id == org_id)
    if dataset_id is not None:
        stmt = stmt.where(AnomalyDetection.dataset_id == dataset_id)
    if severity is not None:
        stmt = stmt.where(AnomalyDetection.severity == severity)
    return list(db.scalars(stmt.order_by(AnomalyDetection.detected_at.desc()).limit(100)).all())


def get_org_anomaly(db: Session, org_id: UUID, anomaly_id: UUID) -> AnomalyDetection:
    anom = db.scalar(
        select(AnomalyDetection).where(
            AnomalyDetection.id == anomaly_id,
            AnomalyDetection.organization_id == org_id,
        )
    )
    if not anom:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Anomaly not found.")
    return anom


def get_dataset_metrics_and_baseline(
    db: Session,
    org_id: UUID,
    dataset_id: UUID,
    metric_name: str = "row_count",
    column_name: str = "__dataset__",
) -> DatasetMetricsResponse:
    get_org_dataset(db, org_id, dataset_id)
    obs = list(
        db.scalars(
            select(MetricObservation)
            .where(
                MetricObservation.organization_id == org_id,
                MetricObservation.dataset_id == dataset_id,
                MetricObservation.metric_name == metric_name,
                MetricObservation.column_name == column_name,
            )
            .order_by(MetricObservation.observed_at.asc())
            .limit(100)
        ).all()
    )
    stats = compute_baseline([o.metric_value for o in obs])
    baseline = BaselineSummaryOut(
        metric_name=metric_name,
        column_name=column_name,
        count=stats.count,
        established=stats.established,
        mean=stats.mean,
        std=stats.std,
        median=stats.median,
        q25=stats.q25,
        q75=stats.q75,
        iqr=stats.iqr,
    )
    return DatasetMetricsResponse(observations=obs, baseline=baseline)  # type: ignore[arg-type]
