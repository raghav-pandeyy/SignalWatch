from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class MetricObservationOut(BaseModel):
    id: UUID
    metric_name: str
    column_name: str
    metric_value: float
    observed_at: datetime

    model_config = {"from_attributes": True}


class BaselineSummaryOut(BaseModel):
    metric_name: str
    column_name: str
    count: int
    established: bool
    mean: float
    std: float
    median: float
    q25: float
    q75: float
    iqr: float


class DatasetMetricsResponse(BaseModel):
    observations: list[MetricObservationOut]
    baseline: BaselineSummaryOut | None


class AnomalyDetectionOut(BaseModel):
    id: UUID
    organization_id: UUID
    dataset_id: UUID
    metric_name: str
    column_name: str
    observed_value: float
    expected_baseline: float
    deviation_score: float
    detection_method: str
    severity: str
    supporting_evidence: dict
    detected_at: datetime

    model_config = {"from_attributes": True}
