"""Password, access-token, refresh-token, and CSRF primitives."""

import base64
import hashlib
import hmac
import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import TypedDict
from uuid import UUID

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_password_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=19456,
    parallelism=1,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)
_DUMMY_PASSWORD_HASH = _password_hasher.hash("dermaguard-invalid-login-padding")


class TokenClaims(TypedDict):
    """Verified access-token claims used by authorization dependencies."""

    sub: str
    org_id: str
    role: str
    sid: str
    iat: int
    exp: int
    iss: str


def hash_password(password: str) -> str:
    """Hash a password with Argon2id."""

    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify an Argon2id hash without leaking mismatch details."""

    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def dummy_password_hash() -> str:
    """Return the fixed padding hash for uniform unknown-account verification."""

    return _DUMMY_PASSWORD_HASH


def hash_secret(value: str) -> str:
    """Return a one-way digest for refresh or CSRF secrets."""

    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def new_secret() -> str:
    """Generate a high-entropy URL-safe opaque secret."""

    return secrets.token_urlsafe(32)


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def create_access_token(
    *,
    secret: str,
    user_id: UUID,
    org_id: UUID,
    role: str,
    session_id: UUID,
    expires_minutes: int,
    now: datetime | None = None,
) -> str:
    """Create a signed, short-lived HS256 access token."""

    current_time = now or datetime.now(UTC)
    issued_at = int(current_time.timestamp())
    payload: TokenClaims = {
        "sub": str(user_id),
        "org_id": str(org_id),
        "role": role,
        "sid": str(session_id),
        "iat": issued_at,
        "exp": int((current_time + timedelta(minutes=expires_minutes)).timestamp()),
        "iss": "dermaguard-api",
    }
    header = _b64encode(b'{"alg":"HS256","typ":"JWT"}')
    body = _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header}.{body}".encode("ascii")
    signature = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{body}.{_b64encode(signature)}"


def decode_access_token(token: str, *, secret: str, now: datetime | None = None) -> TokenClaims:
    """Validate JWT structure, issuer, signature, and expiry."""

    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Invalid access token.")
    header_part, payload_part, signature_part = parts
    signing_input = f"{header_part}.{payload_part}".encode("ascii")
    expected_signature = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    if not hmac.compare_digest(expected_signature, _b64decode(signature_part)):
        raise ValueError("Invalid access token.")

    header = json.loads(_b64decode(header_part))
    payload = json.loads(_b64decode(payload_part))
    if not isinstance(header, dict) or header != {"alg": "HS256", "typ": "JWT"}:
        raise ValueError("Invalid access token.")
    if not isinstance(payload, dict):
        raise ValueError("Invalid access token.")

    required_claims = ("sub", "org_id", "role", "sid", "iat", "exp", "iss")
    if any(claim not in payload for claim in required_claims):
        raise ValueError("Invalid access token.")
    if payload["iss"] != "dermaguard-api" or not isinstance(payload["exp"], int):
        raise ValueError("Invalid access token.")
    if not all(isinstance(payload[key], str) for key in ("sub", "org_id", "role", "sid")):
        raise ValueError("Invalid access token.")
    if payload["exp"] <= int((now or datetime.now(UTC)).timestamp()):
        raise ValueError("Access token expired.")
    return payload  # type: ignore[return-value]


def make_refresh_token(org_id: UUID, session_id: UUID) -> str:
    """Embed non-secret tenant/session keys so refresh lookup stays tenant-scoped."""

    return f"{org_id}.{session_id}.{new_secret()}"


def parse_refresh_token(token: str) -> tuple[UUID, UUID]:
    """Parse the routing IDs from an opaque refresh cookie."""

    parts = token.split(".")
    if len(parts) != 3 or len(parts[2]) < 32:
        raise ValueError("Invalid refresh token.")
    return UUID(parts[0]), UUID(parts[1])
