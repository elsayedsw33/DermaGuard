"""Database operations for demo authentication and session rotation."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth import AuthIpLimit, Organization, RefreshSession, User


async def get_organization_by_slug(session: AsyncSession, slug: str) -> Organization | None:
    """Resolve a clinic slug before setting tenant scope during login."""

    result = await session.scalars(select(Organization).where(Organization.slug == slug))
    return result.one_or_none()


async def get_organization_by_id(session: AsyncSession, org_id: UUID) -> Organization | None:
    """Resolve organization display data for the signed-in user's clinic."""

    result = await session.scalars(select(Organization).where(Organization.id == org_id))
    return result.one_or_none()


async def get_user_by_email(
    session: AsyncSession, *, org_id: UUID, email: str, lock: bool = False
) -> User | None:
    """Find a login user within the provided clinic."""

    statement = select(User).where(User.org_id == org_id, User.email == email)
    if lock:
        statement = statement.with_for_update()
    result = await session.scalars(statement)
    return result.one_or_none()


async def get_user_by_id(session: AsyncSession, *, org_id: UUID, user_id: UUID) -> User | None:
    """Find a user by ID and clinic; both predicates are always required."""

    result = await session.scalars(select(User).where(User.org_id == org_id, User.id == user_id))
    return result.one_or_none()


async def get_refresh_session(
    session: AsyncSession,
    *,
    org_id: UUID,
    session_id: UUID,
    token_hash: str | None = None,
    lock: bool = False,
) -> RefreshSession | None:
    """Find a refresh session with mandatory clinic scoping."""

    statement = select(RefreshSession).where(
        RefreshSession.org_id == org_id,
        RefreshSession.id == session_id,
    )
    if token_hash is not None:
        statement = statement.where(RefreshSession.token_hash == token_hash)
    if lock:
        statement = statement.with_for_update()
    result = await session.scalars(statement)
    return result.one_or_none()


async def revoke_user_sessions(
    session: AsyncSession, *, org_id: UUID, user_id: UUID, now: datetime
) -> None:
    """Revoke active sessions for one user inside the same clinic."""

    active = await session.scalars(
        select(RefreshSession).where(
            RefreshSession.org_id == org_id,
            RefreshSession.user_id == user_id,
            RefreshSession.revoked_at.is_(None),
        )
    )
    for refresh_session in active:
        refresh_session.revoked_at = now


async def get_ip_limit(
    session: AsyncSession, ip_hash: str, *, lock: bool = False
) -> AuthIpLimit | None:
    """Read an IP throttle record by its keyed digest."""

    statement = select(AuthIpLimit).where(AuthIpLimit.ip_hash == ip_hash)
    if lock:
        statement = statement.with_for_update()
    result = await session.scalars(statement)
    return result.one_or_none()


async def increment_ip_failures(
    session: AsyncSession,
    *,
    ip_hash: str,
    now: datetime,
    window_minutes: int,
    limit: int,
) -> AuthIpLimit:
    """Increment the IP failure window, resetting it when the window has elapsed."""

    record = await get_ip_limit(session, ip_hash, lock=True)
    if record is None:
        record = AuthIpLimit(
            ip_hash=ip_hash,
            failed_count=1,
            window_started_at=now,
        )
        session.add(record)
    else:
        window_start = record.window_started_at
        if window_start.tzinfo is None:
            window_start = window_start.replace(tzinfo=UTC)
        if now - window_start >= timedelta(minutes=window_minutes):
            record.failed_count = 1
            record.window_started_at = now
            record.locked_until = None
        else:
            record.failed_count += 1
        if record.failed_count >= limit:
            record.locked_until = now + timedelta(minutes=window_minutes)
    await session.flush()
    return record


async def clear_ip_failures(session: AsyncSession, ip_hash: str) -> None:
    """Clear the failed-login window after successful authentication."""

    await session.execute(delete(AuthIpLimit).where(AuthIpLimit.ip_hash == ip_hash))
