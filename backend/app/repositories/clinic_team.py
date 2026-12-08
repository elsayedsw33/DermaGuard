"""Tenant-scoped queries for clinic administrators and review assignments."""

from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth import (
    ClinicReviewAdmin,
    ClinicSpecialtyVisibility,
    ClinicVisibilityChange,
    Organization,
    SpecialtyAssignment,
    User,
)


async def has_review_admin_grant(session: AsyncSession, *, org_id: UUID, user_id: UUID) -> bool:
    grant = await session.scalar(
        select(ClinicReviewAdmin.id).where(
            ClinicReviewAdmin.org_id == org_id, ClinicReviewAdmin.user_id == user_id
        )
    )
    return grant is not None


async def list_doctor_assignments(
    session: AsyncSession, *, org_id: UUID
) -> list[tuple[UUID, str, str | None]]:
    rows = await session.execute(
        select(User.id, User.email, SpecialtyAssignment.specialty)
        .outerjoin(
            SpecialtyAssignment,
            and_(
                SpecialtyAssignment.org_id == User.org_id,
                SpecialtyAssignment.doctor_id == User.id,
                SpecialtyAssignment.revoked_at.is_(None),
            ),
        )
        .where(User.org_id == org_id, User.role == "clinician", User.is_active.is_(True))
        .order_by(User.email, SpecialtyAssignment.specialty)
    )
    return [(doctor_id, email, specialty) for doctor_id, email, specialty in rows]


async def lock_doctor(session: AsyncSession, *, org_id: UUID, doctor_id: UUID) -> User | None:
    """Serialize assignment edits without blocking the review's user foreign key."""

    result = await session.scalars(
        select(User)
        .where(
            User.org_id == org_id,
            User.id == doctor_id,
            User.role == "clinician",
            User.is_active.is_(True),
        )
        .with_for_update(key_share=True)
    )
    return result.one_or_none()


async def get_assignment(
    session: AsyncSession,
    *,
    org_id: UUID,
    doctor_id: UUID,
    specialty: str,
    lock: bool = False,
    include_revoked: bool = False,
) -> SpecialtyAssignment | None:
    statement = select(SpecialtyAssignment).where(
        SpecialtyAssignment.org_id == org_id,
        SpecialtyAssignment.doctor_id == doctor_id,
        SpecialtyAssignment.specialty == specialty,
    )
    if not include_revoked:
        statement = statement.where(SpecialtyAssignment.revoked_at.is_(None))
    if lock:
        statement = statement.with_for_update()
    return (await session.scalars(statement.limit(1))).first()


async def grant_assignment(
    session: AsyncSession, *, org_id: UUID, doctor_id: UUID, specialty: str, assigned_by: UUID
) -> None:
    session.add(
        SpecialtyAssignment(
            org_id=org_id, doctor_id=doctor_id, specialty=specialty, assigned_by=assigned_by
        )
    )
    await session.flush()


async def get_specialty_visibility(
    session: AsyncSession, *, org_id: UUID
) -> ClinicSpecialtyVisibility | None:
    result = await session.scalars(
        select(ClinicSpecialtyVisibility).where(ClinicSpecialtyVisibility.org_id == org_id)
    )
    return result.one_or_none()


async def save_specialty_visibility(
    session: AsyncSession,
    *,
    org_id: UUID,
    actor_id: UUID,
    hidden_specialties: list[str],
    request_id: str | None,
) -> None:
    # Lock the clinic row to serialize the initial insert and subsequent edits.
    await session.execute(
        select(Organization.id).where(Organization.id == org_id).with_for_update(key_share=True)
    )
    preferences = await get_specialty_visibility(session, org_id=org_id)
    if preferences is None:
        session.add(ClinicSpecialtyVisibility(org_id=org_id, hidden_specialties=hidden_specialties))
    else:
        preferences.hidden_specialties = hidden_specialties
    session.add(
        ClinicVisibilityChange(
            org_id=org_id,
            actor_id=actor_id,
            hidden_specialties=hidden_specialties,
            request_id=request_id,
        )
    )
