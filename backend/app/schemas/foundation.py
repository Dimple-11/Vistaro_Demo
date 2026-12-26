from datetime import datetime
from typing import Any
from pydantic import BaseModel, EmailStr, Field


class SignUpRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    workspace_name: str = Field(min_length=2, max_length=255)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    id: str
    email: str
    full_name: str
    is_active: bool

    model_config = {"from_attributes": True}


class WorkspaceCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)


class OnboardingRequest(BaseModel):
    business_type: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=2000)
    audience: str = Field(min_length=1, max_length=500)
    offerings: str = Field(min_length=1, max_length=1000)
    brand_tone: str = Field(min_length=1, max_length=200)
    colors: list[str] = Field(default_factory=list)
    goals: list[str] = Field(default_factory=list)
    tools_currently_used: list[str] = Field(default_factory=list)
    monthly_tool_spend_inr: float = Field(ge=0, default=0)
    weekly_coordination_hours: float = Field(ge=0, default=0)


class WorkspaceResponse(BaseModel):
    id: str
    name: str
    slug: str
    role: str
    onboarding_completed: bool
    onboarding_data: dict[str, Any]
    kill_switch_active: bool
    created_at: datetime


class InviteMemberRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    role: str = Field(pattern="^(owner|editor|approver|viewer)$")
    temporary_password: str | None = Field(default=None, min_length=8, max_length=128)


class CreateInviteRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    role: str = Field(pattern="^(owner|editor|approver|viewer)$")


class AcceptInviteRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, min_length=2, max_length=255)


class InviteResponse(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class UpdateMemberRoleRequest(BaseModel):
    role: str = Field(pattern="^(owner|editor|approver|viewer)$")


class MemberResponse(BaseModel):
    id: str
    user_id: str
    email: str
    full_name: str
    role: str
    created_at: datetime
