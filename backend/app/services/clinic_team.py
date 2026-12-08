"""Manage which clinicians may review each specialty in a clinic."""

import logging
from typing import cast
from uuid import UUID

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiProblemError
from app.db.base import utc_now
from app.repositories import clinic_team as repository
from app.schemas.cases import DemoSpecialty
from app.schemas.clinic_team import ClinicDoctor, SpecialtyVisibility
from app.services.auth import AuthenticatedUser, set_tenant_scope

logger = logging.getLogger("dermaguard.clinic_team")


async def has_admin_access(session: AsyncSession, *, user: AuthenticatedUser) -> bool:
    await set_tenant_scope(session, user.org_id)
    return await repository.has_review_admin_grant(session, org_id=user.org_id, user_id=user.id)


async def list_doctors(session: AsyncSession, *, user: AuthenticatedUser) -> list[ClinicDoctor]:
    if not await has_admin_access(session, user=user):
        raise ApiProblemError(403)
    doctors: dict[UUID, ClinicDoctor] = {}
    for doctor_id, email, specialty in await repository.list_doctor_assignments(
        session, org_id=user.org_id
    ):
        entry = doctors.setdefault(
            doctor_id, ClinicDoctor(id=doctor_id, email=email, specialties=[])
        )
        if specialty is not None:
            entry.specialties.append(cast(DemoSpecialty, specialty))
    logger.info("clinic_doctors_listed org_id=%s user_id=%s", user.org_id, user.id)
    return list(doctors.values())


async def change_assignment(
    session: AsyncSession,
    *,
    user: AuthenticatedUser,
    doctor_id: UUID,
    specialty: DemoSpecialty,
    assigned: bool,
) -> None:
    if not await has_admin_access(session, user=user):
        raise ApiProblemError(403)
    doctor = await repository.lock_doctor(session, org_id=user.org_id, doctor_id=doctor_id)
    if doctor is None:
        raise ApiProblemError(404)
    current = await repository.get_assignment(
        session, org_id=user.org_id, doctor_id=doctor_id, specialty=specialty, lock=True
    )
    if assigned and current is None:
        await repository.grant_assignment(
            session,
            org_id=user.org_id,
            doctor_id=doctor_id,
            specialty=specialty,
            assigned_by=user.id,
        )
    elif not assigned and current is not None:
        current.revoked_by = user.id
        current.revoked_at = utc_now()
    await session.commit()


async def get_specialty_visibility(
    session: AsyncSession, *, user: AuthenticatedUser
) -> SpecialtyVisibility:
    await set_tenant_scope(session, user.org_id)
    preferences = await repository.get_specialty_visibility(session, org_id=user.org_id)
    return SpecialtyVisibility.model_validate(
        {"hidden_specialties": preferences.hidden_specialties if preferences else []}
    )


async def save_specialty_visibility(
    session: AsyncSession, *, user: AuthenticatedUser, request: Request, value: SpecialtyVisibility
) -> SpecialtyVisibility:
    if not await has_admin_access(session, user=user):
        raise ApiProblemError(403)
    await repository.save_specialty_visibility(
        session,
        org_id=user.org_id,
        actor_id=user.id,
        hidden_specialties=list(value.hidden_specialties),
        request_id=getattr(request.state, "request_id", None),
    )
    await session.commit()
    return value
