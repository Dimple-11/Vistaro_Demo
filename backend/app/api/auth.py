from datetime import datetime, timezone
import hashlib
import re
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from jwt import PyJWTError
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import bearer_scheme, get_current_user
from app.core.credits import initialize_demo_credits
from app.core.database import get_db, set_workspace_rls
from app.core.security import (
    WorkspaceRole,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.foundation import AuditEvent, Membership, RevokedToken, User, Workspace
from app.models.muse_foundation import WorkspaceInvite
from app.schemas.foundation import (
    AcceptInviteRequest,
    LoginRequest,
    RefreshRequest,
    SignUpRequest,
    TokenResponse,
    UserResponse,
)
from app.services.points import initialize_workspace_points

router = APIRouter(prefix="/auth", tags=["Auth"])
limiter = Limiter(key_func=get_remote_address)


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "workspace"
    return f"{base}-{str(uuid4())[:6]}"


@router.post("/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
def signup(request: Request, body: SignUpRequest, db: Session = Depends(get_db)) -> TokenResponse:
    existing = db.query(User).filter(User.email == body.email.lower()).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    user = User(
        email=body.email.lower(),
        full_name=body.full_name.strip(),
        hashed_password=hash_password(body.password),
    )
    db.add(user)
    db.flush()

    db.execute(text("SELECT set_config('app.current_user_id', :uid, true)"), {"uid": str(user.id)})

    workspace = Workspace(
        name=body.workspace_name.strip(),
        slug=_slugify(body.workspace_name),
        created_by=user.id,
    )
    db.add(workspace)
    db.flush()

    set_workspace_rls(db, workspace.id)
    initialize_demo_credits(db, workspace)
    initialize_workspace_points(db, workspace, plan_code="free")

    membership = Membership(
        user_id=user.id,
        workspace_id=workspace.id,
        role=WorkspaceRole.OWNER.value,
    )
    db.add(membership)

    audit = AuditEvent(
        workspace_id=workspace.id,
        actor_type="user",
        actor_id=user.id,
        event_type="workspace.created",
        resource_type="workspace",
        resource_id=workspace.id,
        details={"workspace_name": workspace.name},
    )
    db.add(audit)
    db.flush()

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


@router.post("/login", response_model=TokenResponse)
@limiter.limit("20/minute")
def login(request: Request, body: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.query(User).filter(User.email == body.email.lower(), User.is_active.is_(True)).first()
    if not user or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh(body: RefreshRequest, db: Session = Depends(get_db)) -> TokenResponse:
    try:
        payload = decode_token(body.refresh_token)
    except PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    if payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")

    jti = payload.get("jti")
    if jti and db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token revoked")

    user_id = payload.get("sub")
    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    if jti:
        db.add(RevokedToken(jti=jti))

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    body: RefreshRequest | None = None,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> None:
    for raw_token in [credentials.credentials if credentials else None, body.refresh_token if body else None]:
        if not raw_token:
            continue
        try:
            payload = decode_token(raw_token)
            jti = payload.get("jti")
            if jti and not db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
                db.add(RevokedToken(jti=jti))
        except PyJWTError:
            pass


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(user)


@router.post("/accept-invite", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
def accept_invite(request: Request, body: AcceptInviteRequest, db: Session = Depends(get_db)) -> TokenResponse:
    token_hash = hashlib.sha256(body.token.encode("utf-8")).hexdigest()
    from app.core.database import AdminSessionLocal

    with AdminSessionLocal() as admin_db:
        invite = (
            admin_db.query(WorkspaceInvite)
            .filter(WorkspaceInvite.token_hash == token_hash)
            .with_for_update()
            .first()
        )
        if not invite or invite.revoked_at is not None or invite.accepted_at is not None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invite link is invalid or already used")
        now = datetime.now(timezone.utc)
        if invite.expires_at < now:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invite link has expired")

        user = admin_db.query(User).filter(User.email == invite.email.lower()).first()
        if not user:
            user = User(
                email=invite.email.lower(),
                full_name=(body.full_name or invite.full_name).strip(),
                hashed_password=hash_password(body.password),
            )
            admin_db.add(user)
            admin_db.flush()

        existing = (
            admin_db.query(Membership)
            .filter(Membership.user_id == user.id, Membership.workspace_id == invite.workspace_id)
            .first()
        )
        if not existing:
            admin_db.add(Membership(user_id=user.id, workspace_id=invite.workspace_id, role=invite.role))

        invite.accepted_at = now
        admin_db.add(
            AuditEvent(
                workspace_id=invite.workspace_id,
                actor_type="user",
                actor_id=user.id,
                event_type="member.invite_accepted",
                resource_type="workspace_invite",
                resource_id=invite.id,
                details={"email": user.email, "role": invite.role},
            )
        )
        admin_db.commit()
        user_id = user.id

    return TokenResponse(
        access_token=create_access_token(user_id),
        refresh_token=create_refresh_token(user_id),
    )
