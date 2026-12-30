from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.ai_investigation.models import InvestigationStatus


class Hypothesis(BaseModel):
    statement: str
    confidence: Literal["LOW", "MEDIUM", "HIGH"]
    supporting_metrics: list[str] = Field(default_factory=list)
    is_hypothesis: Literal[True] = True


class InvestigationStep(BaseModel):
    step_order: int
    action: str
    rationale: str


class IncidentInvestigationReport(BaseModel):
    summary: str
    confirmed_findings: list[str] = Field(default_factory=list)
    hypotheses: list[Hypothesis] = Field(default_factory=list)
    supporting_evidence: list[str] = Field(default_factory=list)
    recommended_steps: list[InvestigationStep] = Field(default_factory=list)
    impact_assessment: str | None = None
    insufficient_evidence_notes: list[str] = Field(default_factory=list)


class EvidencePackage(BaseModel):
    incident_id: str
    category: str
    severity: str
    title: str
    description: str
    affected_metric: str | None
    observed_value: str | None
    expected_value: str | None
    dataset_name: str
    source_type: str
    failed_rules: list[dict] = Field(default_factory=list)
    recent_observations: list[dict] = Field(default_factory=list)
    baseline_summary: dict | None = None
    recent_schema_changes: list[dict] = Field(default_factory=list)
    related_incidents: list[dict] = Field(default_factory=list)


class IncidentInvestigationOut(BaseModel):
    id: UUID
    incident_id: UUID
    provider: str
    model_name: str
    status: InvestigationStatus
    structured_report: IncidentInvestigationReport | None
    error_message: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
