from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.modules.profiling.models import ProfilingStatus


class ColumnProfileOut(BaseModel):
    id: UUID
    column_name: str
    inferred_type: str
    native_type: str
    null_count: int
    null_percentage: float
    distinct_count: int
    duplicate_percentage: float
    numeric_stats: dict | None
    top_values: list[dict] | None

    model_config = {"from_attributes": True}


class ProfilingRunSummaryOut(BaseModel):
    id: UUID
    dataset_id: UUID
    status: ProfilingStatus
    row_count: int
    column_count: int
    size_bytes: int | None
    started_at: datetime
    completed_at: datetime | None
    error_message: str | None

    model_config = {"from_attributes": True}


class ProfilingRunDetailOut(ProfilingRunSummaryOut):
    column_profiles: list[ColumnProfileOut] = []


class ColumnComparisonOut(BaseModel):
    column_name: str
    null_pct_before: float | None
    null_pct_after: float | None
    null_pct_delta: float | None
    distinct_before: int | None
    distinct_after: int | None


class ProfilingComparisonOut(BaseModel):
    run_a_id: UUID
    run_b_id: UUID
    row_count_before: int
    row_count_after: int
    row_count_delta: int
    column_count_before: int
    column_count_after: int
    columns: list[ColumnComparisonOut]
