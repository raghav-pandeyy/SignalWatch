from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.auth.dependencies import OrgContext, require_role
from app.modules.auth.models import OrganizationRole
from app.modules.dashboard.schemas import DashboardSummaryOut, DashboardTrendsOut
from app.modules.dashboard.service import get_dashboard_summary, get_dashboard_trends

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary", response_model=DashboardSummaryOut)
def dashboard_summary(
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> DashboardSummaryOut:
    return get_dashboard_summary(db, ctx.organization.id)


@router.get("/trends", response_model=DashboardTrendsOut)
def dashboard_trends(
    days: int = Query(default=14, ge=1, le=90),
    dataset_id: UUID | None = Query(default=None),
    severity: str | None = Query(default=None),
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> DashboardTrendsOut:
    return get_dashboard_trends(
        db, ctx.organization.id, days=days, dataset_id=dataset_id, severity=severity
    )
