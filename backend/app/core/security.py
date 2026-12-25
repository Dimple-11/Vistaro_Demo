from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

import bcrypt
import jwt

from app.core.config import settings


class WorkspaceRole(str, Enum):
    OWNER = "owner"
    EDITOR = "editor"
    APPROVER = "approver"
    VIEWER = "viewer"


ROLE_PERMISSIONS: dict[str, set[str]] = {
    WorkspaceRole.OWNER.value: {
        "workspace:read",
        "workspace:write",
        "members:manage",
        "policies:manage",
        "goals:write",
        "content:write",
        "leads:write",
        "store:write",
        "billing:manage",
        "approvals:decide",
        "audit:read",
    },
    WorkspaceRole.EDITOR.value: {
        "workspace:read",
        "goals:write",
        "content:write",
        "leads:write",
        "store:write",
        "audit:read",
    },
    WorkspaceRole.APPROVER.value: {
        "workspace:read",
        "approvals:decide",
        "audit:read",
    },
    WorkspaceRole.VIEWER.value: {
        "workspace:read",
        "audit:read",
    },
}


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))


def create_token(
    subject: str,
    token_type: str,
    expires_delta: timedelta,
    extra: dict[str, Any] | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "jti": str(uuid4()),
        "iat": now,
        "exp": now + expires_delta,
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_access_token(user_id: str) -> str:
    return create_token(
        subject=user_id,
        token_type="access",
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )


def create_refresh_token(user_id: str) -> str:
    return create_token(
        subject=user_id,
        token_type="refresh",
        expires_delta=timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )


def decode_token(token: str) -> dict[str, Any]:
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
