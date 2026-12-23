from app.core.security import (
    ROLE_PERMISSIONS,
    WorkspaceRole,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_password_hashing_and_verification() -> None:
    hashed = hash_password("VistaroSecret123!")
    assert hashed != "VistaroSecret123!"
    assert verify_password("VistaroSecret123!", hashed) is True
    assert verify_password("wrong-password", hashed) is False


def test_jwt_access_and_refresh_tokens() -> None:
    access = create_access_token("user-123")
    refresh = create_refresh_token("user-123")

    a_payload = decode_token(access)
    r_payload = decode_token(refresh)

    assert a_payload["sub"] == "user-123"
    assert a_payload["type"] == "access"
    assert r_payload["sub"] == "user-123"
    assert r_payload["type"] == "refresh"
    assert a_payload["jti"] != r_payload["jti"]


def test_rbac_permission_matrix() -> None:
    assert "policies:manage" in ROLE_PERMISSIONS[WorkspaceRole.OWNER.value]
    assert "policies:manage" not in ROLE_PERMISSIONS[WorkspaceRole.EDITOR.value]
    assert "goals:write" in ROLE_PERMISSIONS[WorkspaceRole.EDITOR.value]
    assert "approvals:decide" in ROLE_PERMISSIONS[WorkspaceRole.APPROVER.value]
    assert "goals:write" not in ROLE_PERMISSIONS[WorkspaceRole.APPROVER.value]
    assert ROLE_PERMISSIONS[WorkspaceRole.VIEWER.value] == {"workspace:read", "audit:read"}
