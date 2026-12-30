from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.ai_investigation.evidence_builder import build_evidence_package
from app.modules.ai_investigation.models import IncidentInvestigation, InvestigationStatus
from app.modules.ai_investigation.providers import AIProvider, get_ai_provider
from app.modules.incidents.service import get_org_incident


def run_incident_investigation(
    db: Session,
    org_id: UUID,
    incident_id: UUID,
    provider: AIProvider | None = None,
) -> IncidentInvestigation:
    """Build sanitized evidence and run AI investigation, persisting COMPLETED or FAILED."""
    evidence = build_evidence_package(db, org_id, incident_id)
    ai = provider or get_ai_provider()

    try:
        report = ai.investigate(evidence)
        inv = IncidentInvestigation(
            organization_id=org_id,
            incident_id=incident_id,
            provider=ai.provider_name,
            model_name=ai.model_name,
            status=InvestigationStatus.COMPLETED.value,
            evidence_package=evidence.model_dump(),
            structured_report=report.model_dump(),
            error_message=None,
        )
    except Exception as exc:
        inv = IncidentInvestigation(
            organization_id=org_id,
            incident_id=incident_id,
            provider=ai.provider_name,
            model_name=ai.model_name,
            status=InvestigationStatus.FAILED.value,
            evidence_package=evidence.model_dump(),
            structured_report=None,
            error_message=str(exc),
        )

    db.add(inv)
    db.commit()
    db.refresh(inv)
    return inv


def list_incident_investigations(
    db: Session, org_id: UUID, incident_id: UUID
) -> list[IncidentInvestigation]:
    get_org_incident(db, org_id, incident_id)
    return list(
        db.scalars(
            select(IncidentInvestigation)
            .where(
                IncidentInvestigation.incident_id == incident_id,
                IncidentInvestigation.organization_id == org_id,
            )
            .order_by(IncidentInvestigation.created_at.desc())
        ).all()
    )
