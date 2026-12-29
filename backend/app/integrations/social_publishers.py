"""Unified social OAuth & publishing adapters for LinkedIn (member + org) and X (OAuth 2.0 PKCE).

- Tokens are stored encrypted via AES-256-GCM with workspace_id as AAD (`app.core.encryption`).
- Clearly exposes `setup_required` status when real OAuth credentials are unset.
- Never fakes real publishing: `is_simulated=True` is explicitly recorded in DEMO_MODE.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.config import settings
from app.core.encryption import decrypt_token, encrypt_token
from app.models.muse_foundation import SocialConnection


class SocialPublishError(RuntimeError):
    """Raised when publishing to a social network fails."""


@dataclass
class SocialPlatformConfigStatus:
    platform: str
    configured: bool
    supports_org_posting: bool
    mode: str  # live | demo_simulated | setup_required
    missing_env: list[str]
    scopes: list[str]


def get_platform_config_status() -> list[dict[str, Any]]:
    li_missing = [k for k, v in (
        ("LINKEDIN_CLIENT_ID", settings.LINKEDIN_CLIENT_ID),
        ("LINKEDIN_CLIENT_SECRET", settings.LINKEDIN_CLIENT_SECRET),
        ("LINKEDIN_REDIRECT_URI", settings.LINKEDIN_REDIRECT_URI),
    ) if not v]
    x_missing = [k for k, v in (
        ("X_CLIENT_ID", settings.X_CLIENT_ID),
        ("X_CLIENT_SECRET", settings.X_CLIENT_SECRET),
        ("X_REDIRECT_URI", settings.X_REDIRECT_URI),
    ) if not v]
    meta_missing = [k for k, v in (
        ("META_APP_ID", settings.META_APP_ID),
        ("META_APP_SECRET", settings.META_APP_SECRET),
        ("META_REDIRECT_URI", settings.META_REDIRECT_URI),
    ) if not v]

    meta_ready = settings.MUSE_ENABLE_META and len(meta_missing) == 0
    meta_mode = (
        "live"
        if meta_ready
        else ("setup_required" if settings.MUSE_ENABLE_META else "not_available_yet")
    )

    li_scopes = ["openid", "profile", "w_member_social"]
    if settings.MUSE_ENABLE_LINKEDIN_ORG:
        li_scopes.extend(["w_organization_social", "rw_organization_admin"])

    items = [
        SocialPlatformConfigStatus(
            platform="linkedin",
            configured=len(li_missing) == 0,
            supports_org_posting=settings.MUSE_ENABLE_LINKEDIN_ORG,
            mode="live" if not li_missing else ("demo_simulated" if settings.DEMO_MODE else "setup_required"),
            missing_env=li_missing,
            scopes=li_scopes,
        ),
        SocialPlatformConfigStatus(
            platform="x",
            configured=len(x_missing) == 0,
            supports_org_posting=False,
            mode="live" if not x_missing else ("demo_simulated" if settings.DEMO_MODE else "setup_required"),
            missing_env=x_missing,
            scopes=["tweet.read", "tweet.write", "users.read", "offline.access"],
        ),
        SocialPlatformConfigStatus(
            platform="meta",
            configured=meta_ready,
            supports_org_posting=True,
            mode=meta_mode,
            missing_env=meta_missing,
            scopes=["pages_manage_posts", "pages_read_engagement", "instagram_basic", "instagram_content_publish"],
        ),
    ]
    return [i.__dict__ for i in items]


def generate_pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def build_oauth_authorize_url(
    *,
    platform: str,
    state: str,
    account_type: str = "personal",
    code_challenge: str | None = None,
) -> tuple[str, list[str], str]:
    if platform == "linkedin":
        if not settings.LINKEDIN_CLIENT_ID or not settings.LINKEDIN_REDIRECT_URI:
            raise SocialPublishError("LinkedIn OAuth is not configured (set LINKEDIN_CLIENT_ID and LINKEDIN_REDIRECT_URI).")
        if account_type == "organization" and not settings.MUSE_ENABLE_LINKEDIN_ORG:
            raise SocialPublishError("LinkedIn organization posting is disabled (enable MUSE_ENABLE_LINKEDIN_ORG after app review).")
        scopes = ["openid", "profile", "w_member_social"]
        if account_type == "organization":
            scopes.extend(["w_organization_social", "rw_organization_admin"])
        params = {
            "response_type": "code",
            "client_id": settings.LINKEDIN_CLIENT_ID,
            "redirect_uri": settings.LINKEDIN_REDIRECT_URI,
            "state": state,
            "scope": " ".join(scopes),
        }
        return f"https://www.linkedin.com/oauth/v2/authorization?{urlencode(params)}", scopes, settings.LINKEDIN_REDIRECT_URI

    if platform == "x":
        if not settings.X_CLIENT_ID or not settings.X_REDIRECT_URI:
            raise SocialPublishError("X OAuth is not configured (set X_CLIENT_ID and X_REDIRECT_URI).")
        scopes = ["tweet.read", "tweet.write", "users.read", "offline.access"]
        params = {
            "response_type": "code",
            "client_id": settings.X_CLIENT_ID,
            "redirect_uri": settings.X_REDIRECT_URI,
            "scope": " ".join(scopes),
            "state": state,
            "code_challenge": code_challenge or "",
            "code_challenge_method": "S256",
        }
        return f"https://twitter.com/i/oauth2/authorize?{urlencode(params)}", scopes, settings.X_REDIRECT_URI

    if platform == "meta":
        if not settings.MUSE_ENABLE_META:
            raise SocialPublishError("Meta publishing is disabled (set MUSE_ENABLE_META=true after App Review).")
        if not settings.META_APP_ID or not settings.META_REDIRECT_URI:
            raise SocialPublishError("Meta OAuth is not configured (set META_APP_ID and META_REDIRECT_URI).")
        scopes = ["pages_manage_posts", "pages_read_engagement", "instagram_basic", "instagram_content_publish"]
        params = {
            "client_id": settings.META_APP_ID,
            "redirect_uri": settings.META_REDIRECT_URI,
            "state": state,
            "scope": ",".join(scopes),
            "response_type": "code",
        }
        return f"https://www.facebook.com/v20.0/dialog/oauth?{urlencode(params)}", scopes, settings.META_REDIRECT_URI

    raise SocialPublishError(f"OAuth for platform '{platform}' is not supported.")


def exchange_oauth_code(
    *,
    platform: str,
    code: str,
    redirect_uri: str,
    code_verifier: str | None = None,
) -> dict[str, Any]:
    with httpx.Client(timeout=15.0) as client:
        if platform == "linkedin":
            tok = client.post(
                "https://www.linkedin.com/oauth/v2/accessToken",
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": redirect_uri,
                    "client_id": settings.LINKEDIN_CLIENT_ID,
                    "client_secret": settings.LINKEDIN_CLIENT_SECRET,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            tok.raise_for_status()
            tdata = tok.json()
            access_token = tdata["access_token"]
            me = client.get(
                "https://api.linkedin.com/v2/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            me.raise_for_status()
            profile = me.json()
            return {
                "access_token": access_token,
                "refresh_token": tdata.get("refresh_token"),
                "expires_in": int(tdata.get("expires_in", 3600 * 24 * 60)),
                "account_id": profile.get("sub", "unknown"),
                "account_name": profile.get("name") or profile.get("email") or "LinkedIn Account",
                "scopes": ["openid", "profile", "w_member_social"],
            }

        if platform == "x":
            basic = base64.b64encode(f"{settings.X_CLIENT_ID}:{settings.X_CLIENT_SECRET}".encode()).decode()
            tok = client.post(
                "https://api.twitter.com/2/oauth2/token",
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": redirect_uri,
                    "code_verifier": code_verifier or "",
                },
                headers={
                    "Authorization": f"Basic {basic}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
            )
            tok.raise_for_status()
            tdata = tok.json()
            access_token = tdata["access_token"]
            me = client.get(
                "https://api.twitter.com/2/users/me",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            me.raise_for_status()
            udata = me.json().get("data", {})
            return {
                "access_token": access_token,
                "refresh_token": tdata.get("refresh_token"),
                "expires_in": int(tdata.get("expires_in", 7200)),
                "account_id": udata.get("id", "unknown"),
                "account_name": f"@{udata.get('username', 'x_user')}",
                "scopes": ["tweet.read", "tweet.write", "users.read", "offline.access"],
            }

    raise SocialPublishError(f"Unsupported OAuth exchange platform: {platform}")


def refresh_connection_token(conn: SocialConnection) -> bool:
    """Refresh an expiring OAuth token if refresh_token is available. Returns True if refreshed."""
    if conn.is_simulated:
        return True
    if not conn.refresh_token_encrypted:
        conn.status = "reconnect_required"
        conn.last_error = "Token expired and no refresh token is stored. Please reconnect."
        return False

    refresh_tok = decrypt_token(conn.refresh_token_encrypted, aad=conn.workspace_id)
    try:
        with httpx.Client(timeout=15.0) as client:
            if conn.platform == "linkedin":
                resp = client.post(
                    "https://www.linkedin.com/oauth/v2/accessToken",
                    data={
                        "grant_type": "refresh_token",
                        "refresh_token": refresh_tok,
                        "client_id": settings.LINKEDIN_CLIENT_ID,
                        "client_secret": settings.LINKEDIN_CLIENT_SECRET,
                    },
                )
            elif conn.platform == "x":
                basic = base64.b64encode(f"{settings.X_CLIENT_ID}:{settings.X_CLIENT_SECRET}".encode()).decode()
                resp = client.post(
                    "https://api.twitter.com/2/oauth2/token",
                    data={"grant_type": "refresh_token", "refresh_token": refresh_tok},
                    headers={"Authorization": f"Basic {basic}"},
                )
            else:
                return False
            resp.raise_for_status()
            data = resp.json()
            enc_access, key_id = encrypt_token(data["access_token"], aad=conn.workspace_id)
            conn.access_token_encrypted = enc_access
            conn.token_key_id = key_id
            if data.get("refresh_token"):
                enc_ref, _ = encrypt_token(data["refresh_token"], aad=conn.workspace_id)
                conn.refresh_token_encrypted = enc_ref
            conn.expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(data.get("expires_in", 3600)))
            conn.status = "connected"
            conn.last_error = None
            return True
    except Exception as exc:
        conn.status = "reconnect_required"
        conn.last_error = f"Token refresh failed: {exc}"[:300]
        return False


def publish_to_linkedin(conn: SocialConnection, *, text: str, title: str = "") -> dict[str, Any]:
    if conn.account_type == "organization":
        if not settings.MUSE_ENABLE_LINKEDIN_ORG:
            raise SocialPublishError("LinkedIn organization posting is disabled (MUSE_ENABLE_LINKEDIN_ORG=false).")
        author_urn = (
            conn.account_id
            if conn.account_id.startswith("urn:li:organization:")
            else f"urn:li:organization:{conn.account_id}"
        )
    else:
        author_urn = (
            conn.account_id
            if conn.account_id.startswith("urn:li:person:")
            else f"urn:li:person:{conn.account_id}"
        )

    if conn.is_simulated:
        post_id = hashlib.sha1(f"linkedin:{author_urn}:{title}:{text}".encode("utf-8")).hexdigest()[:12]
        return {
            "platform": "linkedin",
            "author_urn": author_urn,
            "external_post_id": f"sim-li-{post_id}",
            "status": "published",
            "is_simulated": True,
        }

    access_token = decrypt_token(conn.access_token_encrypted, aad=conn.workspace_id)
    payload = {
        "author": author_urn,
        "commentary": text,
        "visibility": "PUBLIC",
        "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    }
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(
            "https://api.linkedin.com/rest/posts",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
                "LinkedIn-Version": "202401",
                "X-Restli-Protocol-Version": "2.0.0",
            },
            json=payload,
        )
        if resp.status_code == 401:
            conn.status = "reconnect_required"
            conn.last_error = "LinkedIn token rejected (401). Please reconnect."
            raise SocialPublishError(conn.last_error)
        if resp.status_code >= 400:
            raise SocialPublishError(f"LinkedIn API error {resp.status_code}: {resp.text[:300]}")
        post_id = resp.headers.get("x-restli-id") or f"li-{hashlib.sha1(text.encode()).hexdigest()[:10]}"
        return {
            "platform": "linkedin",
            "author_urn": author_urn,
            "external_post_id": post_id,
            "status": "published",
            "is_simulated": False,
        }


def publish_to_x(conn: SocialConnection, *, text: str) -> dict[str, Any]:
    tweet_text = text[:280]
    if conn.is_simulated:
        post_id = hashlib.sha1(f"x:{conn.account_id}:{tweet_text}".encode("utf-8")).hexdigest()[:12]
        return {
            "platform": "x",
            "external_post_id": f"sim-x-{post_id}",
            "status": "published",
            "is_simulated": True,
        }

    access_token = decrypt_token(conn.access_token_encrypted, aad=conn.workspace_id)
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(
            "https://api.twitter.com/2/tweets",
            headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
            json={"text": tweet_text},
        )
        if resp.status_code == 401:
            conn.status = "reconnect_required"
            conn.last_error = "X token rejected (401). Please reconnect."
            raise SocialPublishError(conn.last_error)
        if resp.status_code >= 400:
            raise SocialPublishError(f"X API error {resp.status_code}: {resp.text[:300]}")
        data = resp.json().get("data", {})
        return {
            "platform": "x",
            "external_post_id": data.get("id", ""),
            "status": "published",
            "is_simulated": False,
        }


def publish_to_meta(conn: SocialConnection, *, text: str, platform: str = "facebook") -> dict[str, Any]:
    if not settings.MUSE_ENABLE_META:
        raise SocialPublishError("Meta publishing is disabled (MUSE_ENABLE_META=false). Pending App Review.")
    if conn.is_simulated:
        post_id = hashlib.sha1(f"meta:{platform}:{conn.account_id}:{text}".encode("utf-8")).hexdigest()[:12]
        return {
            "platform": platform,
            "external_post_id": f"sim-meta-{post_id}",
            "status": "published",
            "is_simulated": True,
        }
    access_token = decrypt_token(conn.access_token_encrypted, aad=conn.workspace_id)
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(
            f"https://graph.facebook.com/v20.0/{conn.account_id}/feed",
            data={"message": text, "access_token": access_token},
        )
        if resp.status_code == 401:
            conn.status = "reconnect_required"
            conn.last_error = "Meta token rejected (401). Please reconnect."
            raise SocialPublishError(conn.last_error)
        if resp.status_code >= 400:
            raise SocialPublishError(f"Meta Graph API error {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        return {
            "platform": platform,
            "external_post_id": data.get("id", ""),
            "status": "published",
            "is_simulated": False,
        }


def dispatch_social_publish(
    *,
    platform: str,
    title: str,
    body: str,
    connection: SocialConnection | None = None,
) -> dict[str, Any]:
    """Single unified publishing dispatcher for all approved/scheduled items."""
    norm = platform.lower()
    if connection is not None:
        if connection.status != "connected":
            raise SocialPublishError(f"Account '{connection.account_name}' needs reconnection ({connection.status}).")
        if connection.expires_at and connection.expires_at <= datetime.now(timezone.utc):
            if not refresh_connection_token(connection):
                raise SocialPublishError(connection.last_error or "Social connection token expired.")
        if norm == "linkedin":
            return publish_to_linkedin(connection, text=body, title=title)
        if norm in ("x", "twitter"):
            return publish_to_x(connection, text=body)
        if norm in ("facebook", "instagram", "meta"):
            return publish_to_meta(connection, text=body, platform=norm)
        raise SocialPublishError(f"Automated publishing for '{platform}' is not supported.")

    if not settings.DEMO_MODE:
        raise SocialPublishError(f"No connected {platform} account. Connect an account in Social Connections first.")

    post_id = hashlib.sha1(f"{norm}:{title}:{body}".encode("utf-8")).hexdigest()[:12]
    return {
        "platform": norm,
        "external_post_id": f"sim-{norm}-{post_id}",
        "status": "published",
        "is_simulated": True,
        "note": "No live OAuth account connected; recorded as simulated publish in DEMO_MODE.",
    }
