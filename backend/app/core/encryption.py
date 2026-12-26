"""AES-256-GCM envelope encryption for OAuth and third-party integration tokens.

Supports seamless key rotation:
- New values are encrypted with MUSE_TOKEN_ENCRYPTION_KEY under MUSE_TOKEN_ENCRYPTION_KEY_ID.
- Decryption inspects the embedded key_id and falls back to MUSE_TOKEN_ENCRYPTION_OLD_KEYS.
- Ciphertext format: enc:v1:<key_id>:<b64_nonce>:<b64_ciphertext_and_tag>
- Plaintext tokens are never logged.
"""
from __future__ import annotations

import base64
import hashlib
import os
from functools import lru_cache

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import settings

ENVELOPE_PREFIX = "enc:v1:"
NONCE_BYTES = 12


class TokenEncryptionError(Exception):
    """Raised when encrypting or decrypting a secret token fails."""


def _decode_key(raw: str, *, label: str) -> bytes:
    cleaned = raw.strip()
    try:
        key = base64.urlsafe_b64decode(cleaned + "=" * (-len(cleaned) % 4))
    except Exception as exc:
        raise TokenEncryptionError(f"Invalid base64 key material for {label}") from exc
    if len(key) != 32:
        raise TokenEncryptionError(f"Key '{label}' must decode to exactly 32 bytes for AES-256-GCM (got {len(key)})")
    return key


def _build_keyring() -> tuple[str, dict[str, bytes]]:
    active_id = (settings.MUSE_TOKEN_ENCRYPTION_KEY_ID or "k1").strip()
    keyring: dict[str, bytes] = {}

    if settings.MUSE_TOKEN_ENCRYPTION_KEY.strip():
        keyring[active_id] = _decode_key(settings.MUSE_TOKEN_ENCRYPTION_KEY, label=active_id)
    elif settings.APP_ENV.lower() == "production":
        raise TokenEncryptionError("MUSE_TOKEN_ENCRYPTION_KEY is required in production")
    else:
        # Development/test only: deterministically derive a 32-byte key from SECRET_KEY
        keyring[active_id] = hashlib.sha256(f"vistaro-muse-dev:{settings.SECRET_KEY}".encode("utf-8")).digest()

    if settings.MUSE_TOKEN_ENCRYPTION_OLD_KEYS.strip():
        for entry in settings.MUSE_TOKEN_ENCRYPTION_OLD_KEYS.split(","):
            entry = entry.strip()
            if not entry:
                continue
            if ":" not in entry:
                raise TokenEncryptionError("Each entry in MUSE_TOKEN_ENCRYPTION_OLD_KEYS must be 'key_id:base64key'")
            kid, b64k = entry.split(":", 1)
            kid = kid.strip()
            if kid and kid not in keyring:
                keyring[kid] = _decode_key(b64k, label=kid)

    return active_id, keyring


def generate_encryption_key() -> str:
    """Helper to generate a fresh URL-safe base64-encoded 32-byte AES-256 key."""
    return base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")


def encrypt_token(
    plaintext: str,
    *,
    aad: str | None = None,
    key_id: str | None = None,
    key_override: bytes | None = None,
) -> tuple[str, str]:
    """Encrypt a secret token using AES-256-GCM.

    Returns (ciphertext_envelope, key_id_used).
    `aad` (e.g. workspace_id) binds the ciphertext to a tenant so it cannot be transplanted.
    """
    if not plaintext:
        raise TokenEncryptionError("Cannot encrypt an empty token")

    if key_override is not None:
        used_id = key_id or "override"
        key_bytes = key_override
    else:
        active_id, keyring = _build_keyring()
        used_id = key_id or active_id
        if used_id not in keyring:
            raise TokenEncryptionError(f"Unknown encryption key id '{used_id}'")
        key_bytes = keyring[used_id]

    nonce = os.urandom(NONCE_BYTES)
    aesgcm = AESGCM(key_bytes)
    aad_bytes = aad.encode("utf-8") if aad else None
    ct = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), aad_bytes)
    b64_nonce = base64.urlsafe_b64encode(nonce).decode("ascii")
    b64_ct = base64.urlsafe_b64encode(ct).decode("ascii")
    return f"{ENVELOPE_PREFIX}{used_id}:{b64_nonce}:{b64_ct}", used_id


def decrypt_token(
    envelope: str,
    *,
    aad: str | None = None,
    keyring_override: dict[str, bytes] | None = None,
) -> str:
    """Decrypt an AES-256-GCM envelope token using the embedded key_id."""
    if not envelope or not envelope.startswith(ENVELOPE_PREFIX):
        raise TokenEncryptionError("Malformed encrypted token envelope")

    body = envelope[len(ENVELOPE_PREFIX):]
    parts = body.split(":")
    if len(parts) != 3:
        raise TokenEncryptionError("Malformed encrypted token envelope structure")

    used_id, b64_nonce, b64_ct = parts
    keyring = keyring_override if keyring_override is not None else _build_keyring()[1]
    if used_id not in keyring:
        raise TokenEncryptionError(f"Encryption key id '{used_id}' is not available in keyring")

    try:
        nonce = base64.urlsafe_b64decode(b64_nonce + "=" * (-len(b64_nonce) % 4))
        ct = base64.urlsafe_b64decode(b64_ct + "=" * (-len(b64_ct) % 4))
        aad_bytes = aad.encode("utf-8") if aad else None
        plaintext = AESGCM(keyring[used_id]).decrypt(nonce, ct, aad_bytes)
        return plaintext.decode("utf-8")
    except InvalidTag as exc:
        raise TokenEncryptionError("Encrypted token integrity check failed (invalid key or tenant context)") from exc
    except Exception as exc:
        raise TokenEncryptionError("Failed to decrypt token envelope") from exc


def extract_key_id(envelope: str) -> str | None:
    if not envelope or not envelope.startswith(ENVELOPE_PREFIX):
        return None
    parts = envelope[len(ENVELOPE_PREFIX):].split(":")
    return parts[0] if len(parts) == 3 else None


def needs_rotation(envelope: str, *, active_key_id: str | None = None) -> bool:
    current_id = active_key_id or (settings.MUSE_TOKEN_ENCRYPTION_KEY_ID or "k1").strip()
    return extract_key_id(envelope) != current_id


def rotate_token(
    envelope: str,
    *,
    aad: str | None = None,
    keyring_override: dict[str, bytes] | None = None,
    target_key_id: str | None = None,
) -> tuple[str, str]:
    """Decrypt with old/current key and re-encrypt with active/target key."""
    plaintext = decrypt_token(envelope, aad=aad, keyring_override=keyring_override)
    if keyring_override is not None and target_key_id is not None:
        return encrypt_token(plaintext, aad=aad, key_id=target_key_id, key_override=keyring_override[target_key_id])
    return encrypt_token(plaintext, aad=aad, key_id=target_key_id)
