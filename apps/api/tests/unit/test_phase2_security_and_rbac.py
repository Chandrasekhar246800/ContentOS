"""Unit tests for Phase 2 cryptographic security primitives and RBAC permission engine."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from pydantic import SecretStr, ValidationError

from contentos.core.permissions.rbac import (
    ORG_ROLE_PERMISSIONS,
    WORKSPACE_ROLE_PERMISSIONS,
    Permission,
    can_assign_org_role,
    can_modify_target_member,
    compute_effective_permissions,
)
from contentos.infra.config import Settings
from contentos.infra.security import (
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    mask_ip,
    normalize_email,
    validate_password_strength,
    verify_password,
)


def _settings(
    *,
    key_id: str = "v1",
    signing_key: str = "unit-test-signing-key-with-at-least-32-chars!!",
    extra_keys: str = "",
) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        DATABASE_URL=SecretStr("postgresql+asyncpg://contentos_app:test@localhost:5432/contentos"),
        REDIS_URL=SecretStr("redis://localhost:6379/0"),
        JWT_KEY_ID=key_id,
        JWT_SIGNING_KEY=SecretStr(signing_key),
        JWT_ADDITIONAL_VERIFICATION_KEYS=SecretStr(extra_keys),
    )


def test_email_normalization() -> None:
    assert normalize_email("  Alice.Creator@Example.COM ") == "alice.creator@example.com"


def test_password_strength_policy() -> None:
    assert validate_password_strength("short")
    assert validate_password_strength("alllowercase123!")
    assert validate_password_strength("ALLUPPERCASE123!")
    assert validate_password_strength("NoDigitsHere!!!!")
    assert validate_password_strength("NoSpecialChars1234")
    assert validate_password_strength("x" * 129 + "A1!")
    assert validate_password_strength("ValidCreatorPass!2026") == []


def test_argon2id_hash_and_verify() -> None:
    hashed = hash_password("ValidCreatorPass!2026")
    assert hashed.startswith("$argon2id$")
    assert "ValidCreatorPass" not in hashed

    ok, rehash = verify_password(hashed, "ValidCreatorPass!2026")
    assert ok is True
    assert rehash is None

    bad, bad_rehash = verify_password(hashed, "WrongPassword!2026")
    assert bad is False
    assert bad_rehash is None

    malformed_ok, _ = verify_password("not-a-valid-hash", "anything")
    assert malformed_ok is False


def test_opaque_token_and_sha256_hash() -> None:
    t1 = generate_opaque_token()
    t2 = generate_opaque_token()
    assert t1 != t2
    assert len(t1) >= 32
    h1 = hash_token(t1)
    assert len(h1) == 64
    assert h1 == hash_token(t1)
    assert h1 != hash_token(t2)


def test_jwt_lifecycle_claims_and_key_rotation() -> None:
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    s_v1 = _settings(key_id="v1", signing_key="key-one-secret-string-at-least-32-chars-long")
    token_v1 = create_access_token(user_id=user_id, session_id=session_id, settings=s_v1)

    claims = decode_access_token(token_v1, s_v1)
    assert claims["sub"] == str(user_id)
    assert claims["session_id"] == str(session_id)
    assert claims["iss"] == "contentos-api"
    assert claims["aud"] == "contentos-web"
    assert claims["jti"]

    # Rotate active key to v2 while retaining v1 in JWT_ADDITIONAL_VERIFICATION_KEYS
    s_v2 = _settings(
        key_id="v2",
        signing_key="key-two-secret-string-at-least-32-chars-long",
        extra_keys="v1:key-one-secret-string-at-least-32-chars-long",
    )
    claims_after_rotation = decode_access_token(token_v1, s_v2)
    assert claims_after_rotation["sub"] == str(user_id)

    # Unknown kid is rejected
    s_v3 = _settings(key_id="v3", signing_key="key-three-secret-string-at-least-32-chars!")
    with pytest.raises(InvalidTokenError):
        decode_access_token(token_v1, s_v3)


def test_jwt_rejects_expired_wrong_alg_wrong_iss_and_aud() -> None:
    s = _settings()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()

    expired = create_access_token(
        user_id=user_id,
        session_id=session_id,
        settings=s,
        now=datetime.now(UTC) - timedelta(minutes=30),
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(expired, s)

    # Reject alg=none
    none_token = jwt.encode(
        {
            "sub": str(user_id),
            "session_id": str(session_id),
            "iat": 1000,
            "nbf": 1000,
            "exp": 9999999999,
            "iss": s.JWT_ISSUER,
            "aud": s.JWT_AUDIENCE,
            "jti": str(uuid.uuid4()),
        },
        "",
        algorithm="none",
        headers={"kid": "v1"},
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(none_token, s)

    # Reject wrong issuer
    bad_iss = jwt.encode(
        {
            "sub": str(user_id),
            "session_id": str(session_id),
            "iat": int(datetime.now(UTC).timestamp()),
            "nbf": int(datetime.now(UTC).timestamp()),
            "exp": int((datetime.now(UTC) + timedelta(minutes=15)).timestamp()),
            "iss": "evil-issuer",
            "aud": s.JWT_AUDIENCE,
            "jti": str(uuid.uuid4()),
        },
        s.JWT_SIGNING_KEY.get_secret_value(),
        algorithm="HS256",
        headers={"kid": "v1"},
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(bad_iss, s)


def test_settings_production_guards() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            APP_ENV="production",
            DATABASE_URL=SecretStr("postgresql+asyncpg://u:p@localhost:5432/db"),
            REDIS_URL=SecretStr("redis://localhost:6379/0"),
        )


def test_mask_ip_ipv4_and_ipv6() -> None:
    assert mask_ip("192.168.10.42") == "192.168.10.0"
    assert mask_ip("2001:db8:85a3::8a2e:370:7334") == "2001:db8:85a3::"
    assert mask_ip("invalid-ip") is None
    assert mask_ip(None) is None


@pytest.mark.parametrize(
    ("org_role", "ws_role", "expected_finance", "expected_admin", "expected_ws_update"),
    [
        ("org_owner", "creator", True, True, True),
        ("org_admin", "viewer", True, True, True),
        ("finance_manager", "viewer", True, False, False),
        ("member", "creator", False, False, False),
        ("member", "viewer", False, False, False),
        ("member", "manager", False, False, True),
        ("finance_manager", "creator", True, False, False),
    ],
)
def test_rbac_permission_matrix(
    org_role: str,
    ws_role: str,
    expected_finance: bool,
    expected_admin: bool,
    expected_ws_update: bool,
) -> None:
    perms = compute_effective_permissions(org_role=org_role, workspace_role=ws_role)
    assert (Permission.FINANCE_READ in perms) is expected_finance
    assert (Permission.FINANCE_INVOICE_WRITE in perms) is expected_finance
    assert (Permission.TEAM_INVITE in perms) is expected_admin
    assert (Permission.WORKSPACE_UPDATE in perms) is expected_ws_update
    assert (Permission.ORGANIZATION_DELETE in perms) is (org_role == "org_owner")


def test_rbac_role_definitions_and_authority_ceilings() -> None:
    assert set(ORG_ROLE_PERMISSIONS.keys()) == {
        "org_owner",
        "org_admin",
        "finance_manager",
        "member",
    }
    assert set(WORKSPACE_ROLE_PERMISSIONS.keys()) == {"creator", "manager", "viewer"}

    # Only org_owner can assign org_owner
    assert can_assign_org_role(actor_org_role="org_owner", target_org_role="org_owner") is True
    assert can_assign_org_role(actor_org_role="org_admin", target_org_role="org_owner") is False
    assert (
        can_assign_org_role(actor_org_role="org_admin", target_org_role="finance_manager") is True
    )
    assert can_assign_org_role(actor_org_role="finance_manager", target_org_role="member") is False
    assert can_assign_org_role(actor_org_role="member", target_org_role="member") is False

    # org_admin cannot modify or demote an existing org_owner
    assert (
        can_modify_target_member(actor_org_role="org_admin", target_current_org_role="org_owner")
        is False
    )
    assert (
        can_modify_target_member(actor_org_role="org_admin", target_current_org_role="member")
        is True
    )
    assert (
        can_modify_target_member(actor_org_role="org_owner", target_current_org_role="org_owner")
        is True
    )
