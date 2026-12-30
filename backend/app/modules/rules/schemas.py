from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.rules.models import RuleCheckStatus, RuleSeverity


class QualityRuleCreate(BaseModel):
    dataset_id: UUID
    name: str = Field(min_length=2, max_length=160)
    description: str | None = None
    column_name: str | None = Field(default=None, max_length=160)
    rule_type: str = Field(min_length=2, max_length=64)
    config: dict = Field(default_factory=dict)
    severity: RuleSeverity = RuleSeverity.MEDIUM
    is_enabled: bool = True
    frequency_minutes: int = Field(default=60, ge=5, le=10080)


class QualityRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = None
    config: dict | None = None
    severity: RuleSeverity | None = None
    is_enabled: bool | None = None
    frequency_minutes: int | None = Field(default=None, ge=5, le=10080)


class QualityRuleOut(BaseModel):
    id: UUID
    organization_id: UUID
    dataset_id: UUID
    name: str
    description: str | None
    column_name: str | None
    rule_type: str
    config: dict
    severity: RuleSeverity
    is_enabled: bool
    frequency_minutes: int
    created_at: datetime

    model_config = {"from_attributes": True}


class QualityCheckRunOut(BaseModel):
    id: UUID
    rule_id: UUID
    dataset_id: UUID
    status: RuleCheckStatus
    measured_value: str | None
    expected_value: str | None
    details: dict | None
    error_message: str | None
    executed_at: datetime

    model_config = {"from_attributes": True}
