from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.modules.auth.models import OrganizationRole


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    organization_name: str = Field(min_length=2, max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str


class OrganizationOut(BaseModel):
    id: UUID
    name: str
    slug: str
    created_at: datetime

    model_config = {"from_attributes": True}


class MembershipOut(BaseModel):
    organization_id: UUID
    organization_name: str
    organization_slug: str
    role: OrganizationRole


class UserOut(BaseModel):
    id: UUID
    email: EmailStr
    full_name: str
    is_active: bool
    created_at: datetime
    memberships: list[MembershipOut] = []

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut


class CreateOrganizationRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class AddMemberRequest(BaseModel):
    email: EmailStr
    role: OrganizationRole = OrganizationRole.VIEWER


class UpdateMemberRoleRequest(BaseModel):
    role: OrganizationRole


class OrganizationMemberOut(BaseModel):
    user_id: UUID
    email: EmailStr
    full_name: str
    role: OrganizationRole
    joined_at: datetime
