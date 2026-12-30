from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.modules.auth.models import OrganizationMembership
from app.modules.incidents.models import (
    Incident,
    IncidentAssignment,
    IncidentCategory,
    IncidentComment,
    IncidentSeverity,
    IncidentStatus,
)

_ALLOWED_TRANSITIONS: dict[IncidentStatus, set[IncidentStatus]] = {
    IncidentStatus.OPEN: {
        IncidentStatus.INVESTIGATING,
        IncidentStatus.RESOLVED,
        IncidentStatus.IGNORED,
    },
    IncidentStatus.INVESTIGATING: {
        IncidentStatus.OPEN,
        IncidentStatus.RESOLVED,
        IncidentStatus.IGNORED,
    },
    IncidentStatus.RESOLVED: {IncidentStatus.OPEN},
    IncidentStatus.IGNORED: {IncidentStatus.OPEN},
}


def create_or_deduplicate_incident(
    db: Session,
    *,
    organization_id: UUID,
    dataset_id: UUID,
    data_source_id: UUID,
    dedup_key: str,
    category: IncidentCategory,
    severity: IncidentSeverity,
    title: str,
    description: str,
    affected_metric: str | None = None,
    observed_value: str | None = None,
    expected_value: str | None = None,
    evidence: dict | None = None,
) -> tuple[Incident, bool]:
    """Create an incident or update an active OPEN/INVESTIGATING incident with same dedup_key.

    Returns (incident, created_new).
    """
    existing = db.scalar(
        select(Incident).where(
            Incident.organization_id == organization_id,
            Incident.dedup_key == dedup_key,
            Incident.status.in_([IncidentStatus.OPEN.value, IncidentStatus.INVESTIGATING.value]),
        )
    )
    now = datetime.now(UTC)
    if existing:
        existing.occurrence_count += 1
        existing.last_seen_at = now
        existing.observed_value = observed_value
        existing.expected_value = expected_value
        if evidence:
            existing.evidence = evidence
        db.commit()
        db.refresh(existing)
        return existing, False

    incident = Incident(
        organization_id=organization_id,
        dataset_id=dataset_id,
        data_source_id=data_source_id,
        dedup_key=dedup_key,
        category=category.value,
        severity=severity.value,
        status=IncidentStatus.OPEN.value,
        title=title[:255],
        description=description,
        affected_metric=affected_metric,
        observed_value=observed_value,
        expected_value=expected_value,
        evidence=evidence or {},
    )
    db.add(incident)
    db.commit()
    db.refresh(incident)
    return incident, True


def list_org_incidents(
    db: Session,
    org_id: UUID,
    status_filter: IncidentStatus | None = None,
    severity_filter: IncidentSeverity | None = None,
    dataset_id: UUID | None = None,
) -> list[Incident]:
    stmt = select(Incident).where(Incident.organization_id == org_id)
    if status_filter is not None:
        stmt = stmt.where(Incident.status == status_filter.value)
    if severity_filter is not None:
        stmt = stmt.where(Incident.severity == severity_filter.value)
    if dataset_id is not None:
        stmt = stmt.where(Incident.dataset_id == dataset_id)
    return list(db.scalars(stmt.order_by(Incident.last_seen_at.desc()).limit(100)).all())


def get_org_incident(db: Session, org_id: UUID, incident_id: UUID) -> Incident:
    inc = db.scalar(
        select(Incident)
        .options(selectinload(Incident.comments), selectinload(Incident.assignments))
        .where(
            Incident.id == incident_id,
            Incident.organization_id == org_id,
        )
    )
    if not inc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")
    return inc


def transition_incident_status(
    db: Session,
    org_id: UUID,
    incident_id: UUID,
    new_status: IncidentStatus,
    resolution_notes: str | None = None,
) -> Incident:
    inc = get_org_incident(db, org_id, incident_id)
    current = IncidentStatus(inc.status)
    if new_status == current:
        return inc
    if new_status not in _ALLOWED_TRANSITIONS[current]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status transition from {current.value} to {new_status.value}.",
        )
    inc.status = new_status.value
    if resolution_notes is not None:
        inc.resolution_notes = resolution_notes
    if new_status in {IncidentStatus.RESOLVED, IncidentStatus.IGNORED}:
        inc.resolved_at = datetime.now(UTC)
    else:
        inc.resolved_at = None
    db.commit()
    return get_org_incident(db, org_id, incident_id)


def assign_incident(
    db: Session,
    org_id: UUID,
    incident_id: UUID,
    assigned_to_user_id: UUID,
    assigned_by_user_id: UUID,
) -> IncidentAssignment:
    get_org_incident(db, org_id, incident_id)
    member = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == org_id,
            OrganizationMembership.user_id == assigned_to_user_id,
        )
    )
    if not member:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assignee must be a member of the organization.",
        )
    assignment = IncidentAssignment(
        incident_id=incident_id,
        assigned_to_user_id=assigned_to_user_id,
        assigned_by_user_id=assigned_by_user_id,
    )
    db.add(assignment)
    db.commit()
    db.refresh(assignment)
    return assignment


def add_incident_comment(
    db: Session,
    org_id: UUID,
    incident_id: UUID,
    user_id: UUID,
    body: str,
) -> IncidentComment:
    get_org_incident(db, org_id, incident_id)
    comment = IncidentComment(incident_id=incident_id, user_id=user_id, body=body.strip())
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return comment
