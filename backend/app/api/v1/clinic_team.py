"""Clinic review administration endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.db.session import get_session
from app.schemas.cases import DemoSpecialty
from app.schemas.clinic_team import (
    AssignmentChange,
    AssignmentStatus,
    ClinicDoctor,
    ReviewAdminAccess,
)
from app.services import clinic_team as service
from app.services.auth import AuthenticatedUser

router = APIRouter(tags=["clinic review administration"])


@router.get("/access", response_model=ReviewAdminAccess)
async def review_admin_access(
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> ReviewAdminAccess:
    response.headers["Cache-Control"] = "private, no-store"
    return ReviewAdminAccess(allowed=await service.has_admin_access(session, user=user))


@router.get("/doctors", response_model=list[ClinicDoctor])
async def review_admin_doctors(
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> list[ClinicDoctor]:
    response.headers["Cache-Control"] = "private, no-store"
    return await service.list_doctors(session, user=user)


@router.put("/doctors/{doctor_id}/specialties/{specialty}", response_model=AssignmentStatus)
async def update_specialty_assignment(
    doctor_id: UUID,
    specialty: DemoSpecialty,
    body: AssignmentChange,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> AssignmentStatus:
    await service.change_assignment(
        session, user=user, doctor_id=doctor_id, specialty=specialty, assigned=body.assigned
    )
    return AssignmentStatus(assigned=body.assigned)
