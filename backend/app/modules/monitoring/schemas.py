from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.workers.models import JobStatus


class ScheduledJobOut(BaseModel):
    id: UUID
    organization_id: UUID
    dataset_id: UUID
    job_type: str
    celery_task_id: str | None
    status: JobStatus
    attempt_count: int
    started_at: datetime
    finished_at: datetime | None
    error_message: str | None

    model_config = {"from_attributes": True}
