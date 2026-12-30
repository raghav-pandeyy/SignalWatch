from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.auth.dependencies import OrgContext, require_role
from app.modules.auth.models import OrganizationRole
from app.modules.incidents.models import IncidentSeverity, IncidentStatus
from app.modules.incidents.schemas import (
    IncidentAssignmentCreate,
    IncidentAssignmentOut,
    IncidentCommentCreate,
    IncidentCommentOut,
    IncidentDetailOut,
    IncidentStatusUpdate,
    IncidentSummaryOut,
)
from app.modules.incidents.service import (
    add_incident_comment,
    assign_incident,
    get_org_incident,
    list_org_incidents,
    transition_incident_status,
)

router = APIRouter(prefix="/incidents", tags=["Incidents"])


@router.get("", response_model=list[IncidentSummaryOut])
def list_incidents(
    status_filter: IncidentStatus | None = Query(default=None, alias="status"),
    severity: IncidentSeverity | None = Query(default=None),
    dataset_id: UUID | None = Query(default=None),
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> list[IncidentSummaryOut]:
    return [
        IncidentSummaryOut.model_validate(i)
        for i in list_org_incidents(
            db,
            ctx.organization.id,
            status_filter=status_filter,
            severity_filter=severity,
            dataset_id=dataset_id,
        )
    ]


@router.get("/{incident_id}", response_model=IncidentDetailOut)
def get_incident(
    incident_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> IncidentDetailOut:
    return IncidentDetailOut.model_validate(get_org_incident(db, ctx.organization.id, incident_id))


@router.patch("/{incident_id}/status", response_model=IncidentDetailOut)
def update_incident_status(
    incident_id: UUID,
    payload: IncidentStatusUpdate,
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> IncidentDetailOut:
    inc = transition_incident_status(
        db, ctx.organization.id, incident_id, payload.status, payload.resolution_notes
    )
    return IncidentDetailOut.model_validate(inc)


@router.post(
    "/{incident_id}/assign",
    response_model=IncidentAssignmentOut,
    status_code=status.HTTP_201_CREATED,
)
def assign_incident_endpoint(
    incident_id: UUID,
    payload: IncidentAssignmentCreate,
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> IncidentAssignmentOut:
    assignment = assign_incident(
        db, ctx.organization.id, incident_id, payload.assigned_to_user_id, ctx.user.id
    )
    return IncidentAssignmentOut.model_validate(assignment)


@router.post(
    "/{incident_id}/comments",
    response_model=IncidentCommentOut,
    status_code=status.HTTP_201_CREATED,
)
def comment_on_incident(
    incident_id: UUID,
    payload: IncidentCommentCreate,
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> IncidentCommentOut:
    comment = add_incident_comment(db, ctx.organization.id, incident_id, ctx.user.id, payload.body)
    return IncidentCommentOut.model_validate(comment)
