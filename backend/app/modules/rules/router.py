from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.auth.dependencies import OrgContext, require_role
from app.modules.auth.models import OrganizationRole
from app.modules.rules.schemas import (
    QualityCheckRunOut,
    QualityRuleCreate,
    QualityRuleOut,
    QualityRuleUpdate,
)
from app.modules.rules.service import (
    create_quality_rule,
    delete_org_rule,
    execute_quality_rule,
    get_org_rule,
    list_org_rules,
    list_rule_runs,
    update_org_rule,
)

router = APIRouter(prefix="/rules", tags=["Quality Rules"])


@router.post("", response_model=QualityRuleOut, status_code=status.HTTP_201_CREATED)
def create_rule(
    payload: QualityRuleCreate,
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> QualityRuleOut:
    return QualityRuleOut.model_validate(create_quality_rule(db, ctx.organization.id, payload))


@router.get("", response_model=list[QualityRuleOut])
def list_rules(
    dataset_id: UUID | None = Query(default=None),
    is_enabled: bool | None = Query(default=None),
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> list[QualityRuleOut]:
    return [
        QualityRuleOut.model_validate(r)
        for r in list_org_rules(db, ctx.organization.id, dataset_id=dataset_id, is_enabled=is_enabled)
    ]


@router.get("/{rule_id}", response_model=QualityRuleOut)
def get_rule(
    rule_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> QualityRuleOut:
    return QualityRuleOut.model_validate(get_org_rule(db, ctx.organization.id, rule_id))


@router.patch("/{rule_id}", response_model=QualityRuleOut)
def patch_rule(
    rule_id: UUID,
    payload: QualityRuleUpdate,
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> QualityRuleOut:
    return QualityRuleOut.model_validate(update_org_rule(db, ctx.organization.id, rule_id, payload))


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(
    rule_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> None:
    delete_org_rule(db, ctx.organization.id, rule_id)


@router.post("/{rule_id}/execute", response_model=QualityCheckRunOut, status_code=status.HTTP_201_CREATED)
def run_rule(
    rule_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> QualityCheckRunOut:
    return QualityCheckRunOut.model_validate(execute_quality_rule(db, ctx.organization.id, rule_id))


@router.get("/{rule_id}/runs", response_model=list[QualityCheckRunOut])
def get_rule_runs(
    rule_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> list[QualityCheckRunOut]:
    return [
        QualityCheckRunOut.model_validate(r)
        for r in list_rule_runs(db, ctx.organization.id, rule_id)
    ]
