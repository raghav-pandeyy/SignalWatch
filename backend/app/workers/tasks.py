import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.celery_app import celery_app
from app.core.db import SessionLocal
from app.core.redis import get_redis_client
from app.modules.anomalies.service import record_observations_and_detect_anomalies
from app.modules.datasets.models import MonitoredDataset
from app.modules.incidents.models import IncidentCategory, IncidentSeverity
from app.modules.incidents.service import create_or_deduplicate_incident
from app.modules.notifications.service import notify_incident_created
from app.modules.profiling.service import run_dataset_profiling
from app.modules.rules.models import QualityRule, RuleCheckStatus
from app.modules.rules.service import build_evaluation_context, execute_quality_rule
from app.modules.schema_drift.detector import detect_and_persist_schema_drift
from app.workers.models import JobStatus, ScheduledJob

logger = logging.getLogger(__name__)


def execute_dataset_monitoring_pipeline(
    db: Session,
    org_id: UUID,
    dataset_id: UUID,
    job: ScheduledJob | None = None,
    attempt: int = 1,
) -> ScheduledJob:
    """Execute profiling + enabled quality rules with Redis idempotency lock."""
    if job is None:
        job = ScheduledJob(
            organization_id=org_id,
            dataset_id=dataset_id,
            job_type="DATASET_MONITORING",
            status=JobStatus.PENDING.value,
        )
        db.add(job)
        db.flush()

    redis_client = get_redis_client()
    lock_key = f"monitoring_lock:{dataset_id}"
    acquired = redis_client.set(lock_key, str(job.id), nx=True, ex=300)
    if not acquired:
        job.status = JobStatus.SKIPPED_DUPLICATE.value
        job.finished_at = datetime.now(UTC)
        job.error_message = "Skipped: monitoring job already running for this dataset."
        db.commit()
        db.refresh(job)
        return job

    job.status = JobStatus.RUNNING.value
    job.attempt_count = attempt
    db.commit()

    try:
        profiling_run = run_dataset_profiling(db, org_id, dataset_id)
        dataset = db.get(MonitoredDataset, dataset_id)
        if dataset is not None:
            observed_cols = [
                {
                    "name": cp.column_name,
                    "data_type": cp.inferred_type,
                    "is_nullable": cp.null_count > 0,
                }
                for cp in profiling_run.column_profiles
            ]
            sv, drift_changed = detect_and_persist_schema_drift(db, org_id, dataset, observed_cols)
            if drift_changed and sv and sv.has_breaking_change:
                inc, created = create_or_deduplicate_incident(
                    db,
                    organization_id=org_id,
                    dataset_id=dataset_id,
                    data_source_id=dataset.data_source_id,
                    dedup_key=f"schema_drift:{dataset_id}",
                    category=IncidentCategory.SCHEMA_DRIFT,
                    severity=IncidentSeverity.HIGH,
                    title=f"Breaking schema drift on {dataset.display_name}",
                    description="Removed columns or incompatible data type changes detected.",
                    affected_metric="schema_version",
                    observed_value=f"v{sv.version_number}",
                    expected_value=f"v{sv.version_number - 1}",
                    evidence=sv.diff_from_previous or {},
                )
                if created:
                    notify_incident_created(db, inc)

        eval_ctx = build_evaluation_context(db, org_id, dataset_id, latest_run=profiling_run)
        rules = list(
            db.scalars(
                select(QualityRule).where(
                    QualityRule.organization_id == org_id,
                    QualityRule.dataset_id == dataset_id,
                    QualityRule.is_enabled.is_(True),
                )
            ).all()
        )
        for rule in rules:
            check_run = execute_quality_rule(db, org_id, rule.id, ctx=eval_ctx)
            if check_run.status == RuleCheckStatus.FAIL.value and dataset is not None:
                inc, created = create_or_deduplicate_incident(
                    db,
                    organization_id=org_id,
                    dataset_id=dataset_id,
                    data_source_id=dataset.data_source_id,
                    dedup_key=f"rule:{rule.id}",
                    category=IncidentCategory.QUALITY_RULE_FAILURE,
                    severity=IncidentSeverity(rule.severity),
                    title=f"Rule failed: {rule.name}",
                    description=f"Quality rule '{rule.name}' ({rule.rule_type}) failed.",
                    affected_metric=rule.rule_type,
                    observed_value=check_run.measured_value,
                    expected_value=check_run.expected_value,
                    evidence={"rule_id": str(rule.id), "details": check_run.details or {}},
                )
                if created:
                    notify_incident_created(db, inc)

        anomalies = record_observations_and_detect_anomalies(db, org_id, dataset_id, profiling_run)
        for anom in anomalies:
            if (
                anom.severity in {"MEDIUM", "HIGH", "CRITICAL"}
                and dataset is not None
            ):
                inc, created = create_or_deduplicate_incident(
                    db,
                    organization_id=org_id,
                    dataset_id=dataset_id,
                    data_source_id=dataset.data_source_id,
                    dedup_key=f"anomaly:{dataset_id}:{anom.metric_name}:{anom.column_name}",
                    category=IncidentCategory.ANOMALY,
                    severity=IncidentSeverity(anom.severity),
                    title=f"Anomaly detected on {anom.metric_name} ({anom.column_name})",
                    description=(
                        f"Observed {anom.observed_value} vs baseline {anom.expected_baseline} "
                        f"via {anom.detection_method}."
                    ),
                    affected_metric=anom.metric_name,
                    observed_value=str(anom.observed_value),
                    expected_value=str(anom.expected_baseline),
                    evidence=anom.supporting_evidence,
                )
                if created:
                    notify_incident_created(db, inc)

        job.status = JobStatus.COMPLETED.value
        job.finished_at = datetime.now(UTC)
        db.commit()
        db.refresh(job)
        return job
    except Exception as exc:
        job.status = JobStatus.FAILED.value
        job.error_message = str(exc)
        job.finished_at = datetime.now(UTC)
        db.commit()
        db.refresh(job)
        raise
    finally:
        try:
            redis_client.delete(lock_key)
        except Exception:
            logger.warning("Failed to release lock %s", lock_key)


@celery_app.task(
    bind=True,
    name="app.workers.tasks.run_dataset_monitoring",
    max_retries=3,
    soft_time_limit=120,
    time_limit=150,
)
def run_dataset_monitoring(self, org_id_str: str, dataset_id_str: str, job_id_str: str | None = None):
    """Celery task wrapper for dataset monitoring with retries and timeout handling."""
    db = SessionLocal()
    try:
        org_id = UUID(org_id_str)
        dataset_id = UUID(dataset_id_str)
        job = db.get(ScheduledJob, UUID(job_id_str)) if job_id_str else None
        if job and self.request.id:
            job.celery_task_id = self.request.id
            db.commit()

        result_job = execute_dataset_monitoring_pipeline(
            db, org_id, dataset_id, job=job, attempt=self.request.retries + 1
        )
        return {"job_id": str(result_job.id), "status": result_job.status}
    except SoftTimeLimitExceeded:
        if job_id_str:
            j = db.get(ScheduledJob, UUID(job_id_str))
            if j:
                j.status = JobStatus.FAILED.value
                j.error_message = "Task exceeded soft time limit."
                j.finished_at = datetime.now(UTC)
                db.commit()
        raise
    except Exception as exc:
        countdown = min(60, 2 ** self.request.retries)
        raise self.retry(exc=exc, countdown=countdown) from exc
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.dispatch_due_datasets")
def dispatch_due_datasets() -> int:
    """Periodic Beat task that enqueues monitoring for due enabled datasets."""
    db = SessionLocal()
    enqueued = 0
    try:
        now = datetime.now(UTC)
        datasets = list(
            db.scalars(select(MonitoredDataset).where(MonitoredDataset.monitoring_enabled.is_(True))).all()
        )
        for ds in datasets:
            last = ds.last_profiled_at
            if last is not None and last.tzinfo is None:
                last = last.replace(tzinfo=UTC)
            due = last is None or (now - last) >= timedelta(minutes=ds.check_interval_minutes)
            if due:
                job = ScheduledJob(
                    organization_id=ds.organization_id,
                    dataset_id=ds.id,
                    job_type="SCHEDULED_MONITORING",
                    status=JobStatus.PENDING.value,
                )
                db.add(job)
                db.commit()
                db.refresh(job)
                run_dataset_monitoring.delay(str(ds.organization_id), str(ds.id), str(job.id))
                enqueued += 1
        return enqueued
    finally:
        db.close()
