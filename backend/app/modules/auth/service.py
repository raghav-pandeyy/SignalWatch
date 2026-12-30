import re
from datetime import UTC, datetime
from uuid import UUID, uuid4

import jwt
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.modules.auth.models import (
    Organization,
    OrganizationMembership,
    OrganizationRole,
    RefreshToken,
    User,
)
from app.modules.auth.schemas import (
    MembershipOut,
    OrganizationMemberOut,
    RegisterRequest,
    TokenResponse,
    UserOut,
)


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "org"
    return f"{base}-{str(uuid4())[:6]}"


def build_user_out(user: User) -> UserOut:
    memberships = [
        MembershipOut(
            organization_id=m.organization_id,
            organization_name=m.organization.name,
            organization_slug=m.organization.slug,
            role=OrganizationRole(m.role),
        )
        for m in user.memberships
    ]
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        created_at=user.created_at,
        memberships=memberships,
    )


def _issue_tokens(db: Session, user: User) -> TokenResponse:
    access_token = create_access_token(subject=str(user.id))
    refresh_token = create_refresh_token(subject=str(user.id))
    decoded = decode_token(refresh_token)
    db.add(
        RefreshToken(
            jti=decoded["jti"],
            user_id=user.id,
            expires_at=datetime.fromtimestamp(decoded["exp"], tz=UTC),
        )
    )
    db.commit()
    db.refresh(user)
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=build_user_out(user),
    )


def register_user(db: Session, payload: RegisterRequest) -> TokenResponse:
    normalized_email = payload.email.strip().lower()
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
    )
    org = Organization(
        name=payload.organization_name.strip(),
        slug=_slugify(payload.organization_name),
    )
    db.add_all([user, org])
    db.flush()

    membership = OrganizationMembership(
        organization_id=org.id,
        user_id=user.id,
        role=OrganizationRole.ADMIN.value,
    )
    db.add(membership)
    db.commit()

    loaded_user = db.scalar(
        select(User)
        .options(selectinload(User.memberships).selectinload(OrganizationMembership.organization))
        .where(User.id == user.id)
    )
    assert loaded_user is not None
    return _issue_tokens(db, loaded_user)


def authenticate_user(db: Session, email: str, password: str) -> TokenResponse:
    normalized_email = email.strip().lower()
    user = db.scalar(
        select(User)
        .options(selectinload(User.memberships).selectinload(OrganizationMembership.organization))
        .where(User.email == normalized_email)
    )
    if not user or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled.",
        )
    return _issue_tokens(db, user)


def refresh_access_token(db: Session, refresh_token_str: str) -> TokenResponse:
    try:
        payload = decode_token(refresh_token_str)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        ) from exc

    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type.",
        )

    stored = db.scalar(select(RefreshToken).where(RefreshToken.jti == payload["jti"]))
    if not stored or stored.revoked:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked.",
        )

    stored.revoked = True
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
    return _issue_tokens(db, user)


def revoke_refresh_token(db: Session, refresh_token_str: str, user_id: UUID) -> None:
    try:
        payload = decode_token(refresh_token_str)
    except jwt.PyJWTError:
        return
    if payload.get("sub") != str(user_id):
        return
    stored = db.scalar(select(RefreshToken).where(RefreshToken.jti == payload.get("jti")))
    if stored:
        stored.revoked = True
        db.commit()


def create_organization(db: Session, user: User, name: str) -> Organization:
    org = Organization(name=name.strip(), slug=_slugify(name))
    db.add(org)
    db.flush()
    db.add(
        OrganizationMembership(
            organization_id=org.id,
            user_id=user.id,
            role=OrganizationRole.ADMIN.value,
        )
    )
    db.commit()
    db.refresh(org)
    return org


def list_org_members(db: Session, organization_id: UUID) -> list[OrganizationMemberOut]:
    rows = db.scalars(
        select(OrganizationMembership)
        .options(selectinload(OrganizationMembership.user))
        .where(OrganizationMembership.organization_id == organization_id)
        .order_by(OrganizationMembership.created_at.asc())
    ).all()
    return [
        OrganizationMemberOut(
            user_id=row.user_id,
            email=row.user.email,
            full_name=row.user.full_name,
            role=OrganizationRole(row.role),
            joined_at=row.created_at,
        )
        for row in rows
    ]


def add_org_member(
    db: Session, organization_id: UUID, email: str, role: OrganizationRole
) -> OrganizationMemberOut:
    target_user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if not target_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User with that email was not found.",
        )

    existing = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == target_user.id,
        )
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this organization.",
        )

    membership = OrganizationMembership(
        organization_id=organization_id,
        user_id=target_user.id,
        role=role.value,
    )
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return OrganizationMemberOut(
        user_id=target_user.id,
        email=target_user.email,
        full_name=target_user.full_name,
        role=OrganizationRole(membership.role),
        joined_at=membership.created_at,
    )


def update_org_member_role(
    db: Session,
    organization_id: UUID,
    target_user_id: UUID,
    new_role: OrganizationRole,
) -> OrganizationMemberOut:
    membership = db.scalar(
        select(OrganizationMembership)
        .options(selectinload(OrganizationMembership.user))
        .where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == target_user_id,
        )
    )
    if not membership:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")

    membership.role = new_role.value
    db.commit()
    db.refresh(membership)
    return OrganizationMemberOut(
        user_id=membership.user_id,
        email=membership.user.email,
        full_name=membership.user.full_name,
        role=OrganizationRole(membership.role),
        joined_at=membership.created_at,
    )


def remove_org_member(
    db: Session,
    organization_id: UUID,
    target_user_id: UUID,
    acting_user_id: UUID,
) -> None:
    if target_user_id == acting_user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admins cannot remove themselves from the organization.",
        )
    membership = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == target_user_id,
        )
    )
    if not membership:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")
    db.delete(membership)
    db.commit()
