from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.datasets.models import HealthStatus


class DatasetSelectRequest(BaseModel):
    data_source_id: UUID
    schema_name: str = Field(default="public", min_length=1, max_length=120)
    table_name: str = Field(min_length=1, max_length=160)
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    check_interval_minutes: int = Field(default=60, ge=5, le=10080)
    columns_snapshot: list[dict] = Field(default_factory=list)


class DatasetUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    monitoring_enabled: bool | None = None
    check_interval_minutes: int | None = Field(default=None, ge=5, le=10080)


class SchemaVersionOut(BaseModel):
    id: UUID
    version_number: int
    columns_snapshot: list[dict]
    diff_from_previous: dict | None
    has_breaking_change: bool
    detected_at: datetime

    model_config = {"from_attributes": True}


class DatasetOut(BaseModel):
    id: UUID
    organization_id: UUID
    data_source_id: UUID
    schema_name: str
    table_name: str
    display_name: str
    monitoring_enabled: bool
    check_interval_minutes: int
    health_status: HealthStatus
    last_profiled_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}
