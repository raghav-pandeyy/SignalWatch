from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.anomalies.schemas import AnomalyDetectionOut, DatasetMetricsResponse
from app.modules.anomalies.service import (
    get_dataset_metrics_and_baseline,
    get_org_anomaly,
    list_org_anomalies,
)
from app.modules.auth.dependencies import OrgContext, require_role
from app.modules.auth.models import OrganizationRole

router = APIRouter(tags=["Anomalies & Metrics"])


@router.get("/anomalies", response_model=list[AnomalyDetectionOut])
def list_anomalies(
    dataset_id: UUID | None = Query(default=None),
    severity: str | None = Query(default=None),
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> list[AnomalyDetectionOut]:
    return [
        AnomalyDetectionOut.model_validate(a)
        for a in list_org_anomalies(db, ctx.organization.id, dataset_id=dataset_id, severity=severity)
    ]


@router.get("/anomalies/{anomaly_id}", response_model=AnomalyDetectionOut)
def get_anomaly(
    anomaly_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> AnomalyDetectionOut:
    return AnomalyDetectionOut.model_validate(get_org_anomaly(db, ctx.organization.id, anomaly_id))


@router.get("/monitoring/datasets/{dataset_id}/metrics", response_model=DatasetMetricsResponse)
def get_dataset_metrics(
    dataset_id: UUID,
    metric_name: str = Query(default="row_count"),
    column_name: str = Query(default="__dataset__"),
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> DatasetMetricsResponse:
    return get_dataset_metrics_and_baseline(
        db, ctx.organization.id, dataset_id, metric_name=metric_name, column_name=column_name
    )
