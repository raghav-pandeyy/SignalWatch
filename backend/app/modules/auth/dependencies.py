from dataclasses import dataclass
from uuid import UUID

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.db import get_db
from app.core.security import decode_token
from app.modules.auth.models import (
    ROLE_HIERARCHY,
    Organization,
    OrganizationMembership,
    OrganizationRole,
    User,
)

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class OrgContext:
    """Verified user + active organization + RBAC role for the current request."""

    user: User
    organization: Organization
    role: OrganizationRole


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
        )
    try:
        payload = decode_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        ) from exc

    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type.",
        )

    user = db.scalar(
        select(User)
        .options(selectinload(User.memberships).selectinload(OrganizationMembership.organization))
        .where(User.id == UUID(payload["sub"]))
    )
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive.",
        )
    return user


def get_org_context(
    user: User = Depends(get_current_user),
    x_organization_id: str | None = Header(default=None, alias="X-Organization-ID"),
) -> OrgContext:
    """Resolve and verify the user's membership in the requested or default organization."""
    if not user.memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User does not belong to any organization.",
        )

    if x_organization_id:
        try:
            requested_org_id = UUID(x_organization_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid X-Organization-ID header.",
            ) from exc

        for membership in user.memberships:
            if membership.organization_id == requested_org_id:
                return OrgContext(
                    user=user,
                    organization=membership.organization,
                    role=OrganizationRole(membership.role),
                )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to the requested organization.",
        )

    default_membership = user.memberships[0]
    return OrgContext(
        user=user,
        organization=default_membership.organization,
        role=OrganizationRole(default_membership.role),
    )


def require_role(minimum_role: OrganizationRole):
    """FastAPI dependency factory enforcing minimum RBAC role within the active organization."""

    def _dependency(ctx: OrgContext = Depends(get_org_context)) -> OrgContext:
        if ROLE_HIERARCHY[ctx.role] < ROLE_HIERARCHY[minimum_role]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires {minimum_role.value} role or higher.",
            )
        return ctx

    return _dependency
