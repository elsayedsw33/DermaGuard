"""Business logic for clinic login, role checks, and rotating sessions."""

import hashlib
import hmac
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from anyio import to_thread
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import ApiProblemError
from app.core.security import (
    create_access_token,
    decode_access_token,
    dummy_password_hash,
    hash_secret,
    make_refresh_token,
    new_secret,
    parse_refresh_token,
    verify_password,
)
from app.models.auth import RefreshSession, User
from app.repositories import auth as repository
from app.schemas.auth import Role

logger = logging.getLogger("dermaguard.auth")


@dataclass(frozen=True)
class AuthenticatedUser:
    """Current account and tenant identity, resolved from persisted records."""

    id: UUID
    org_id: UUID
    organization_name: str
    email: str
    role: Role


@dataclass(frozen=True)
class TokenGrant:
    """Token response data plus cookie secrets for the HTTP boundary."""

    access_token: str
    user: AuthenticatedUser
    refresh_cookie: str
    csrf_cookie: str
    expires_in: int


def _now() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _ip_digest(secret: str, client_ip: str) -> str:
    return hmac.new(secret.encode(), client_ip.encode(), hashlib.sha256).hexdigest()


def _make_user(user: User, organization_name: str) -> AuthenticatedUser:
    role = user.role
    if role not in {"clinician", "staff"}:
        raise ApiProblemError(401)
    return AuthenticatedUser(
        id=user.id,
        org_id=user.org_id,
        organization_name=organization_name,
        email=user.email,
        role=role,  # type: ignore[arg-type]
    )


async def set_tenant_scope(session: AsyncSession, org_id: UUID) -> None:
    """Set transaction-local PostgreSQL RLS context for scoped repository calls."""

    if session.get_bind().dialect.name == "postgresql":
        await session.execute(
            text("SELECT set_config('app.current_org', :org_id, true)"),
            {"org_id": str(org_id)},
        )


def _create_grant(
    *, settings: Settings, user: AuthenticatedUser, session_id: UUID, refresh_cookie: str, csrf: str
) -> TokenGrant:
    return TokenGrant(
        access_token=create_access_token(
            secret=settings.secret_key,
            user_id=user.id,
            org_id=user.org_id,
            role=user.role,
            session_id=session_id,
            expires_minutes=settings.access_token_minutes,
        ),
        user=user,
        refresh_cookie=refresh_cookie,
        csrf_cookie=csrf,
        expires_in=settings.access_token_minutes * 60,
    )


async def _new_refresh_session(
    session: AsyncSession, *, user: AuthenticatedUser, settings: Settings
) -> tuple[RefreshSession, str, str]:
    session_id = uuid4()
    refresh_cookie = make_refresh_token(user.org_id, session_id)
    csrf = new_secret()
    record = RefreshSession(
        id=session_id,
        org_id=user.org_id,
        user_id=user.id,
        token_hash=hash_secret(refresh_cookie),
        csrf_hash=hash_secret(csrf),
        expires_at=_now() + timedelta(days=settings.refresh_token_days),
    )
    session.add(record)
    await session.flush()
    return record, refresh_cookie, csrf


async def login(
    session: AsyncSession,
    *,
    settings: Settings,
    email: str,
    password: str,
    client_ip: str,
    request_id: str | None,
) -> TokenGrant:
    """Authenticate an account, apply lockouts, and issue a rotating session."""

    now = _now()
    ip_hash = _ip_digest(settings.secret_key, client_ip)
    organization = await repository.get_organization_by_slug(session, settings.demo_org_slug)
    if organization is None:
        await to_thread.run_sync(verify_password, password, dummy_password_hash())
        await session.rollback()
        raise ApiProblemError(401)

    await set_tenant_scope(session, organization.id)
    ip_limit = await repository.get_ip_limit(session, ip_hash)
    if ip_limit and ip_limit.locked_until:
        if _as_utc(ip_limit.locked_until) > now:
            raise ApiProblemError(429)

    user = await repository.get_user_by_email(
        session, org_id=organization.id, email=email, lock=True
    )
    is_locked = bool(user and user.locked_until and _as_utc(user.locked_until) > now)
    usable_user = user if user and user.is_active and not is_locked else None
    password_hash = usable_user.password_hash if usable_user else dummy_password_hash()
    password_matches = await to_thread.run_sync(verify_password, password, password_hash)

    if usable_user is None or not password_matches:
        if usable_user is not None:
            usable_user.failed_login_count += 1
            if usable_user.failed_login_count >= 5:
                usable_user.locked_until = now + timedelta(minutes=15)
        await repository.increment_ip_failures(
            session,
            ip_hash=ip_hash,
            now=now,
            window_minutes=settings.auth_ip_window_minutes,
            limit=settings.auth_ip_limit,
        )
        await session.commit()
        logger.info("authentication_failed", extra={"request_id": request_id})
        raise ApiProblemError(401)

    usable_user.failed_login_count = 0
    usable_user.locked_until = None
    await repository.clear_ip_failures(session, ip_hash)
    principal = _make_user(usable_user, organization.name)
    refresh_session, refresh_cookie, csrf = await _new_refresh_session(
        session, user=principal, settings=settings
    )
    await session.commit()
    logger.info("authentication_succeeded", extra={"request_id": request_id})
    return _create_grant(
        settings=settings,
        user=principal,
        session_id=refresh_session.id,
        refresh_cookie=refresh_cookie,
        csrf=csrf,
    )


def _verify_csrf(csrf_cookie: str | None, csrf_header: str | None) -> str:
    if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
        raise ApiProblemError(403)
    return csrf_cookie


async def refresh(
    session: AsyncSession,
    *,
    settings: Settings,
    refresh_cookie: str | None,
    csrf_cookie: str | None,
    csrf_header: str | None,
) -> TokenGrant:
    """Rotate a refresh credential and invalidate the consumed token."""

    csrf = _verify_csrf(csrf_cookie, csrf_header)
    if not refresh_cookie:
        raise ApiProblemError(401)
    try:
        org_id, session_id = parse_refresh_token(refresh_cookie)
    except (ValueError, TypeError):
        raise ApiProblemError(401) from None

    await set_tenant_scope(session, org_id)
    current = await repository.get_refresh_session(
        session,
        org_id=org_id,
        session_id=session_id,
        token_hash=hash_secret(refresh_cookie),
        lock=True,
    )
    if current is None:
        raise ApiProblemError(401)
    now = _now()
    if current.revoked_at is not None:
        await repository.revoke_user_sessions(
            session, org_id=org_id, user_id=current.user_id, now=now
        )
        await session.commit()
        raise ApiProblemError(401)
    if _as_utc(current.expires_at) <= now or not hmac.compare_digest(
        current.csrf_hash, hash_secret(csrf)
    ):
        current.revoked_at = now
        await session.commit()
        raise ApiProblemError(401)

    user = await repository.get_user_by_id(session, org_id=current.org_id, user_id=current.user_id)
    organization = await repository.get_organization_by_id(session, current.org_id)
    if user is None or not user.is_active or organization is None:
        current.revoked_at = now
        await session.commit()
        raise ApiProblemError(401)

    principal = _make_user(user, organization.name)
    new_record, new_cookie, new_csrf = await _new_refresh_session(
        session, user=principal, settings=settings
    )
    current.revoked_at = now
    current.replaced_by_id = new_record.id
    await session.commit()
    return _create_grant(
        settings=settings,
        user=principal,
        session_id=new_record.id,
        refresh_cookie=new_cookie,
        csrf=new_csrf,
    )


async def logout(
    session: AsyncSession,
    *,
    refresh_cookie: str | None,
    csrf_cookie: str | None,
    csrf_header: str | None,
) -> None:
    """Revoke the presented refresh session after validating double-submit CSRF."""

    if not refresh_cookie:
        return
    csrf = _verify_csrf(csrf_cookie, csrf_header)
    try:
        org_id, session_id = parse_refresh_token(refresh_cookie)
    except (ValueError, TypeError):
        return
    await set_tenant_scope(session, org_id)
    record = await repository.get_refresh_session(
        session,
        org_id=org_id,
        session_id=session_id,
        token_hash=hash_secret(refresh_cookie),
        lock=True,
    )
    if (
        record
        and record.revoked_at is None
        and hmac.compare_digest(record.csrf_hash, hash_secret(csrf))
    ):
        record.revoked_at = _now()
    await session.commit()


async def authenticate_access_token(
    session: AsyncSession, *, settings: Settings, token: str
) -> AuthenticatedUser:
    """Validate access token, active session, active user, and tenant ownership."""

    try:
        claims = decode_access_token(token, secret=settings.secret_key)
        user_id = UUID(claims["sub"])
        org_id = UUID(claims["org_id"])
        session_id = UUID(claims["sid"])
    except (ValueError, TypeError, KeyError, UnicodeError):
        raise ApiProblemError(401) from None

    await set_tenant_scope(session, org_id)
    now = _now()
    auth_session = await session.scalar(
        select(RefreshSession).where(
            RefreshSession.id == session_id,
            RefreshSession.org_id == org_id,
            RefreshSession.user_id == user_id,
            RefreshSession.revoked_at.is_(None),
            RefreshSession.expires_at > now,
        )
    )
    if auth_session is None:
        raise ApiProblemError(401)
    user = await repository.get_user_by_id(session, org_id=org_id, user_id=user_id)
    organization = await repository.get_organization_by_id(session, org_id)
    if user is None or not user.is_active or organization is None:
        raise ApiProblemError(401)
    return _make_user(user, organization.name)
