from datetime import datetime, timedelta, timezone
import hashlib
import re
import secrets
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, get_current_user, get_workspace_context, require_permission
from app.core.config import settings
from app.core.credits import initialize_demo_credits
from app.core.database import get_db, set_workspace_rls
from app.core.security import WorkspaceRole, hash_password
from app.integrations.adapters import email_adapter
from app.models.foundation import AuditEvent, Membership, User, Workspace
from app.models.muse_foundation import WorkspaceInvite
from app.schemas.foundation import (
    CreateInviteRequest,
    InviteMemberRequest,
    InviteResponse,
    MemberResponse,
    OnboardingRequest,
    UpdateMemberRoleRequest,
    WorkspaceCreateRequest,
    WorkspaceResponse,
)
from app.services.points import initialize_workspace_points

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "workspace"
    return f"{base}-{str(uuid4())[:6]}"


@router.get("", response_model=list[WorkspaceResponse])
def list_workspaces(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WorkspaceResponse]:
    memberships = db.query(Membership).filter(Membership.user_id == user.id).all()
    results: list[WorkspaceResponse] = []
    for m in memberships:
        ws = db.query(Workspace).filter(Workspace.id == m.workspace_id).first()
        if ws:
            results.append(
                WorkspaceResponse(
                    id=ws.id,
                    name=ws.name,
                    slug=ws.slug,
                    role=m.role,
                    onboarding_completed=ws.onboarding_completed,
                    onboarding_data=ws.onboarding_data,
                    kill_switch_active=ws.kill_switch_active,
                    created_at=ws.created_at,
                )
            )
    return results


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
def create_workspace(
    body: WorkspaceCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceResponse:
    ws = Workspace(
        name=body.name.strip(),
        slug=_slugify(body.name),
        created_by=user.id,
    )
    db.add(ws)
    db.flush()

    set_workspace_rls(db, ws.id)
    initialize_demo_credits(db, ws)
    initialize_workspace_points(db, ws, plan_code="free")

    membership = Membership(
        user_id=user.id,
        workspace_id=ws.id,
        role=WorkspaceRole.OWNER.value,
    )
    db.add(membership)
    db.add(
        AuditEvent(
            workspace_id=ws.id,
            actor_type="user",
            actor_id=user.id,
            event_type="workspace.created",
            resource_type="workspace",
            resource_id=ws.id,
            details={"name": ws.name},
        )
    )
    db.flush()

    return WorkspaceResponse(
        id=ws.id,
        name=ws.name,
        slug=ws.slug,
        role=membership.role,
        onboarding_completed=ws.onboarding_completed,
        onboarding_data=ws.onboarding_data,
        kill_switch_active=ws.kill_switch_active,
        created_at=ws.created_at,
    )


@router.get("/current", response_model=WorkspaceResponse)
def get_current_workspace(ctx: WorkspaceContext = Depends(get_workspace_context)) -> WorkspaceResponse:
    ws = ctx.workspace
    return WorkspaceResponse(
        id=ws.id,
        name=ws.name,
        slug=ws.slug,
        role=ctx.role,
        onboarding_completed=ws.onboarding_completed,
        onboarding_data=ws.onboarding_data,
        kill_switch_active=ws.kill_switch_active,
        created_at=ws.created_at,
    )


@router.post("/current/onboarding", response_model=WorkspaceResponse)
def save_onboarding(
    body: OnboardingRequest,
    ctx: WorkspaceContext = Depends(require_permission("workspace:write")),
    db: Session = Depends(get_db),
) -> WorkspaceResponse:
    ws = ctx.workspace
    ws.onboarding_completed = True
    ws.onboarding_data = body.model_dump()
    db.add(
        AuditEvent(
            workspace_id=ws.id,
            actor_type="user",
            actor_id=ctx.user.id,
            event_type="workspace.onboarded",
            resource_type="workspace",
            resource_id=ws.id,
            details={"business_type": body.business_type},
        )
    )
    db.flush()
    return WorkspaceResponse(
        id=ws.id,
        name=ws.name,
        slug=ws.slug,
        role=ctx.role,
        onboarding_completed=ws.onboarding_completed,
        onboarding_data=ws.onboarding_data,
        kill_switch_active=ws.kill_switch_active,
        created_at=ws.created_at,
    )


@router.get("/current/members", response_model=list[MemberResponse])
def list_members(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[MemberResponse]:
    rows = (
        db.query(Membership, User)
        .join(User, User.id == Membership.user_id)
        .filter(Membership.workspace_id == ctx.workspace.id)
        .all()
    )
    return [
        MemberResponse(
            id=m.id,
            user_id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=m.role,
            created_at=m.created_at,
        )
        for m, u in rows
    ]


@router.post("/current/members", response_model=MemberResponse, status_code=status.HTTP_201_CREATED)
def invite_member(
    body: InviteMemberRequest,
    ctx: WorkspaceContext = Depends(require_permission("members:manage")),
    db: Session = Depends(get_db),
) -> MemberResponse:
    user = db.query(User).filter(User.email == body.email.lower()).first()
    if not user:
        if not body.temporary_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New users must be invited via /api/workspaces/current/invites or given an explicit password.",
            )
        user = User(
            email=body.email.lower(),
            full_name=body.full_name.strip(),
            hashed_password=hash_password(body.temporary_password),
        )
        db.add(user)
        db.flush()

    existing = (
        db.query(Membership)
        .filter(Membership.user_id == user.id, Membership.workspace_id == ctx.workspace.id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User is already a workspace member")

    membership = Membership(
        user_id=user.id,
        workspace_id=ctx.workspace.id,
        role=body.role,
    )
    db.add(membership)
    db.add(
        AuditEvent(
            workspace_id=ctx.workspace.id,
            actor_type="user",
            actor_id=ctx.user.id,
            event_type="member.invited",
            resource_type="membership",
            resource_id=membership.id,
            details={"email": user.email, "role": body.role},
        )
    )
    db.flush()

    return MemberResponse(
        id=membership.id,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=membership.role,
        created_at=membership.created_at,
    )


@router.patch("/current/members/{membership_id}", response_model=MemberResponse)
def update_member_role(
    membership_id: str,
    body: UpdateMemberRoleRequest,
    ctx: WorkspaceContext = Depends(require_permission("members:manage")),
    db: Session = Depends(get_db),
) -> MemberResponse:
    membership = (
        db.query(Membership)
        .filter(Membership.id == membership_id, Membership.workspace_id == ctx.workspace.id)
        .first()
    )
    if not membership:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")

    old_role = membership.role
    membership.role = body.role
    user = db.query(User).filter(User.id == membership.user_id).first()
    db.add(
        AuditEvent(
            workspace_id=ctx.workspace.id,
            actor_type="user",
            actor_id=ctx.user.id,
            event_type="member.role_updated",
            resource_type="membership",
            resource_id=membership.id,
            details={"old_role": old_role, "new_role": body.role},
        )
    )
    db.flush()

    return MemberResponse(
        id=membership.id,
        user_id=membership.user_id,
        email=user.email if user else "",
        full_name=user.full_name if user else "",
        role=membership.role,
        created_at=membership.created_at,
    )


@router.get("/current/invites", response_model=list[InviteResponse])
def list_invites(
    ctx: WorkspaceContext = Depends(require_permission("members:manage")),
    db: Session = Depends(get_db),
) -> list[InviteResponse]:
    rows = (
        db.query(WorkspaceInvite)
        .filter(WorkspaceInvite.workspace_id == ctx.workspace.id)
        .order_by(WorkspaceInvite.created_at.desc())
        .all()
    )
    return [InviteResponse.model_validate(r, from_attributes=True) for r in rows]


@router.post("/current/invites", status_code=status.HTTP_201_CREATED)
def create_invite(
    body: CreateInviteRequest,
    ctx: WorkspaceContext = Depends(require_permission("members:manage")),
    db: Session = Depends(get_db),
) -> dict:
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.INVITE_TOKEN_EXPIRE_HOURS)

    invite = WorkspaceInvite(
        workspace_id=ctx.workspace.id,
        email=body.email.lower(),
        full_name=body.full_name.strip(),
        role=body.role,
        token_hash=token_hash,
        invited_by=ctx.user.id,
        expires_at=expires_at,
    )
    db.add(invite)
    db.flush()

    invite_url = f"{settings.FRONTEND_URL}/accept-invite?token={raw_token}"
    email_res = email_adapter.send(
        recipient=invite.email,
        subject=f"You are invited to {ctx.workspace.name} on Vistaro",
        body=(
            f"Hi {invite.full_name},\n\n"
            f"You have been invited to join '{ctx.workspace.name}' as {invite.role}.\n"
            f"Accept your invite here (expires in {settings.INVITE_TOKEN_EXPIRE_HOURS}h):\n{invite_url}\n"
        ),
    )
    db.add(
        AuditEvent(
            workspace_id=ctx.workspace.id,
            actor_type="user",
            actor_id=ctx.user.id,
            event_type="member.invite_created",
            resource_type="workspace_invite",
            resource_id=invite.id,
            details={"email": invite.email, "role": invite.role, "email_status": email_res.status},
        )
    )
    db.flush()

    payload = InviteResponse.model_validate(invite, from_attributes=True).model_dump(mode="json")
    payload["email_status"] = email_res.status
    payload["is_simulated"] = email_res.is_simulated
    # Raw token is never returned in production once SMTP is configured; only expose in non-prod dev convenience
    if settings.APP_ENV.lower() != "production":
        payload["dev_invite_token"] = raw_token
    return payload


@router.delete("/current/invites/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_invite(
    invite_id: str,
    ctx: WorkspaceContext = Depends(require_permission("members:manage")),
    db: Session = Depends(get_db),
) -> None:
    invite = (
        db.query(WorkspaceInvite)
        .filter(WorkspaceInvite.id == invite_id, WorkspaceInvite.workspace_id == ctx.workspace.id)
        .first()
    )
    if not invite:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invite not found")
    invite.revoked_at = datetime.now(timezone.utc)
    db.add(
        AuditEvent(
            workspace_id=ctx.workspace.id,
            actor_type="user",
            actor_id=ctx.user.id,
            event_type="member.invite_revoked",
            resource_type="workspace_invite",
            resource_id=invite.id,
        )
    )
    db.flush()
