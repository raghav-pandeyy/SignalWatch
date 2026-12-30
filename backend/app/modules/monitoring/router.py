from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.auth.dependencies import OrgContext, require_role
from app.modules.auth.models import OrganizationRole
from app.modules.datasets.service import get_org_dataset
from app.modules.monitoring.schemas import ScheduledJobOut
from app.workers.models import JobStatus, ScheduledJob
from app.workers.tasks import run_dataset_monitoring

router = APIRouter(prefix="/monitoring", tags=["Monitoring"])


@router.post(
    "/datasets/{dataset_id}/run",
    response_model=ScheduledJobOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def trigger_dataset_monitoring(
    dataset_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> ScheduledJobOut:
    dataset = get_org_dataset(db, ctx.organization.id, dataset_id)
    job = ScheduledJob(
        organization_id=ctx.organization.id,
        dataset_id=dataset.id,
        job_type="MANUAL_MONITORING",
        status=JobStatus.PENDING.value,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    async_res = run_dataset_monitoring.delay(
        str(ctx.organization.id), str(dataset.id), str(job.id)
    )
    if async_res and getattr(async_res, "id", None):
        job.celery_task_id = str(async_res.id)
        db.commit()
        db.refresh(job)

    return ScheduledJobOut.model_validate(job)


@router.get("/runs", response_model=list[ScheduledJobOut])
def list_monitoring_runs(
    dataset_id: UUID | None = Query(default=None),
    job_status: JobStatus | None = Query(default=None, alias="status"),
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> list[ScheduledJobOut]:
    stmt = select(ScheduledJob).where(ScheduledJob.organization_id == ctx.organization.id)
    if dataset_id is not None:
        stmt = stmt.where(ScheduledJob.dataset_id == dataset_id)
    if job_status is not None:
        stmt = stmt.where(ScheduledJob.status == job_status.value)
    rows = db.scalars(stmt.order_by(ScheduledJob.started_at.desc()).limit(100)).all()
    return [ScheduledJobOut.model_validate(r) for r in rows]
