from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.auth.dependencies import OrgContext, get_current_user, require_role
from app.modules.auth.models import OrganizationRole, User
from app.modules.auth.schemas import (
    AddMemberRequest,
    CreateOrganizationRequest,
    OrganizationMemberOut,
    OrganizationOut,
    UpdateMemberRoleRequest,
)
from app.modules.auth.service import (
    add_org_member,
    create_organization,
    list_org_members,
    remove_org_member,
    update_org_member_role,
)

router = APIRouter(prefix="/organizations", tags=["Organizations"])


@router.post("", response_model=OrganizationOut, status_code=status.HTTP_201_CREATED)
def create_org(
    payload: CreateOrganizationRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrganizationOut:
    org = create_organization(db, user, payload.name)
    return OrganizationOut.model_validate(org)


@router.get("/current", response_model=OrganizationOut)
def get_current_org(
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
) -> OrganizationOut:
    return OrganizationOut.model_validate(ctx.organization)


@router.get("/members", response_model=list[OrganizationMemberOut])
def list_members(
    ctx: OrgContext = Depends(require_role(OrganizationRole.ADMIN)),
    db: Session = Depends(get_db),
) -> list[OrganizationMemberOut]:
    return list_org_members(db, ctx.organization.id)


@router.post(
    "/members",
    response_model=OrganizationMemberOut,
    status_code=status.HTTP_201_CREATED,
)
def add_member(
    payload: AddMemberRequest,
    ctx: OrgContext = Depends(require_role(OrganizationRole.ADMIN)),
    db: Session = Depends(get_db),
) -> OrganizationMemberOut:
    return add_org_member(db, ctx.organization.id, payload.email, payload.role)


@router.patch("/members/{user_id}", response_model=OrganizationMemberOut)
def update_member_role(
    user_id: UUID,
    payload: UpdateMemberRoleRequest,
    ctx: OrgContext = Depends(require_role(OrganizationRole.ADMIN)),
    db: Session = Depends(get_db),
) -> OrganizationMemberOut:
    return update_org_member_role(db, ctx.organization.id, user_id, payload.role)


@router.delete("/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_member(
    user_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.ADMIN)),
    db: Session = Depends(get_db),
) -> None:
    remove_org_member(db, ctx.organization.id, user_id, ctx.user.id)
