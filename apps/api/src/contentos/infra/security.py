"""Cryptographic primitives: Argon2id password hashing, JWT tokens, high-entropy token hashing."""

from __future__ import annotations

import hashlib
import ipaddress
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from contentos.infra.config import Settings

_PASSWORD_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)

ALLOWED_JWT_ALGORITHM = "HS256"

_UPPER_RE = re.compile(r"[A-Z]")
_LOWER_RE = re.compile(r"[a-z]")
_DIGIT_RE = re.compile(r"[0-9]")
_SPECIAL_RE = re.compile(r"[^A-Za-z0-9\s]")


def normalize_email(email: str) -> str:
    """Normalize email address consistently across auth and invitations."""
    return email.strip().lower()


def validate_password_strength(password: str) -> list[str]:
    """Return list of password policy violations (empty if compliant)."""
    errors: list[str] = []
    if len(password) < 12:
        errors.append("Password must be at least 12 characters long.")
    if len(password) > 128:
        errors.append("Password must not exceed 128 characters.")
    if not _UPPER_RE.search(password):
        errors.append("Password must include at least one uppercase letter.")
    if not _LOWER_RE.search(password):
        errors.append("Password must include at least one lowercase letter.")
    if not _DIGIT_RE.search(password):
        errors.append("Password must include at least one digit.")
    if not _SPECIAL_RE.search(password):
        errors.append("Password must include at least one special character.")
    return errors


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _PASSWORD_HASHER.hash(password)


def verify_password(password_hash: str, plaintext_password: str) -> tuple[bool, str | None]:
    """Verify password with Argon2id; returns (valid, optional_rehash)."""
    try:
        valid = _PASSWORD_HASHER.verify(password_hash, plaintext_password)
    except VerifyMismatchError:
        return False, None
    except Exception:
        return False, None

    if valid and _PASSWORD_HASHER.check_needs_rehash(password_hash):
        return True, _PASSWORD_HASHER.hash(plaintext_password)
    return valid, None


def generate_opaque_token() -> str:
    """Generate a high-entropy 256-bit URL-safe opaque token."""
    return secrets.token_urlsafe(32)


def hash_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest of an opaque token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    settings: Settings,
    now: datetime | None = None,
) -> str:
    """Mint a short-lived signed JWT access token with fixed HS256 algorithm."""
    issued_at = now or datetime.now(UTC)
    expires_at = issued_at + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "session_id": str(session_id),
        "iat": int(issued_at.timestamp()),
        "nbf": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(
        payload,
        settings.JWT_SIGNING_KEY.get_secret_value(),
        algorithm=ALLOWED_JWT_ALGORITHM,
        headers={"kid": settings.JWT_KEY_ID, "typ": "JWT"},
    )
    return str(token)


class InvalidTokenError(Exception):
    """Raised when JWT access token validation fails."""


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    """Validate and decode JWT access token with explicit algorithm allowlist and key rotation."""
    try:
        unverified_header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise InvalidTokenError("Malformed token header.") from exc

    alg = unverified_header.get("alg")
    if alg != ALLOWED_JWT_ALGORITHM:
        raise InvalidTokenError("Unsupported token algorithm.")

    kid = str(unverified_header.get("kid") or settings.JWT_KEY_ID)
    key_map = settings.jwt_verification_keys
    secret = key_map.get(kid)
    if not secret:
        raise InvalidTokenError("Unknown signing key identifier.")

    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[ALLOWED_JWT_ALGORITHM],
            issuer=settings.JWT_ISSUER,
            audience=settings.JWT_AUDIENCE,
            options={
                "require": ["sub", "session_id", "iat", "nbf", "exp", "iss", "aud", "jti"],
                "verify_signature": True,
                "verify_exp": True,
                "verify_nbf": True,
                "verify_iat": True,
                "verify_iss": True,
                "verify_aud": True,
            },
        )
    except jwt.PyJWTError as exc:
        raise InvalidTokenError("Invalid or expired access token.") from exc

    return dict(claims)


def mask_ip(raw_ip: str | None) -> str | None:
    """Mask client IP address for privacy-safe session and audit storage."""
    if not raw_ip:
        return None
    try:
        addr = ipaddress.ip_address(raw_ip.strip())
    except ValueError:
        return None
    if isinstance(addr, ipaddress.IPv4Address):
        parts = str(addr).split(".")
        return f"{parts[0]}.{parts[1]}.{parts[2]}.0"
    net = ipaddress.IPv6Network(f"{addr}/48", strict=False)
    return str(net.network_address)
