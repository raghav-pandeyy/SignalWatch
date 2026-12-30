from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.ai_investigation.schemas import IncidentInvestigationOut
from app.modules.ai_investigation.service import (
    list_incident_investigations,
    run_incident_investigation,
)
from app.modules.auth.dependencies import OrgContext, require_role
from app.modules.auth.models import OrganizationRole

router = APIRouter(prefix="/incidents", tags=["AI Investigation"])


@router.post(
    "/{incident_id}/investigate",
    response_model=IncidentInvestigationOut,
    status_code=status.HTTP_201_CREATED,
)
def investigate_incident(
    incident_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> IncidentInvestigationOut:
    inv = run_incident_investigation(db, ctx.organization.id, incident_id)
    return IncidentInvestigationOut.model_validate(inv)


@router.get("/{incident_id}/investigations", response_model=list[IncidentInvestigationOut])
def get_investigations(
    incident_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> list[IncidentInvestigationOut]:
    return [
        IncidentInvestigationOut.model_validate(i)
        for i in list_incident_investigations(db, ctx.organization.id, incident_id)
    ]
