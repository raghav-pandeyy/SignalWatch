from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.incidents.models import IncidentCategory, IncidentSeverity, IncidentStatus


class IncidentCommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class IncidentCommentOut(BaseModel):
    id: UUID
    user_id: UUID
    body: str
    created_at: datetime

    model_config = {"from_attributes": True}


class IncidentAssignmentCreate(BaseModel):
    assigned_to_user_id: UUID


class IncidentAssignmentOut(BaseModel):
    id: UUID
    assigned_to_user_id: UUID
    assigned_by_user_id: UUID
    assigned_at: datetime

    model_config = {"from_attributes": True}


class IncidentStatusUpdate(BaseModel):
    status: IncidentStatus
    resolution_notes: str | None = Field(default=None, max_length=4000)


class IncidentSummaryOut(BaseModel):
    id: UUID
    organization_id: UUID
    dataset_id: UUID
    data_source_id: UUID
    category: IncidentCategory
    severity: IncidentSeverity
    status: IncidentStatus
    title: str
    description: str
    affected_metric: str | None
    observed_value: str | None
    expected_value: str | None
    occurrence_count: int
    detected_at: datetime
    last_seen_at: datetime
    resolved_at: datetime | None

    model_config = {"from_attributes": True}


class IncidentDetailOut(IncidentSummaryOut):
    evidence: dict
    resolution_notes: str | None
    comments: list[IncidentCommentOut] = []
    assignments: list[IncidentAssignmentOut] = []
