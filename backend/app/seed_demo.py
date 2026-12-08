"""Create the single synthetic clinic and its demo clinician/staff accounts."""

import asyncio
from uuid import UUID, uuid5

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.session import get_engine, get_session_factory
from app.models.auth import ClinicReviewAdmin, Organization, User
from app.models.cases import AuditEvent, Case, Patient
from app.repositories import clinic_team as team_repository
from app.services.auth import set_tenant_scope


def _validate_settings(settings: Settings) -> None:
    if settings.app_env not in {"development", "test"}:
        raise ValueError("Demo accounts may only be seeded in development or test.")
    if len(settings.demo_clinician_password) < 10 or len(settings.demo_staff_password) < 10:
        raise ValueError("Set both demo passwords to at least 10 characters before seeding.")
    accounts = [
        (settings.demo_clinician_email, settings.demo_clinician_password),
        (settings.demo_staff_email, settings.demo_staff_password),
    ]
    if settings.demo_clinic_admin_password:
        accounts.append((settings.demo_clinic_admin_email, settings.demo_clinic_admin_password))
    if settings.demo_second_clinician_password:
        accounts.append(
            (settings.demo_second_clinician_email, settings.demo_second_clinician_password)
        )
    if any(len(password) < 10 for _, password in accounts):
        raise ValueError("Use passwords of at least 10 characters for demo accounts.")
    if len({email.strip().lower() for email, _ in accounts}) != len(accounts) or len(
        {password for _, password in accounts}
    ) != len(accounts):
        raise ValueError("Use distinct emails and passwords for the demo accounts.")


async def _seed_account(
    session: AsyncSession, org_id: UUID, email: str, role: str, password: str
) -> User:
    email = email.strip().lower()
    user = await session.scalar(select(User).where(User.org_id == org_id, User.email == email))
    if user is None:
        user = User(
            org_id=org_id,
            email=email,
            password_hash=hash_password(password),
            role=role,
            is_active=True,
        )
        session.add(user)
        await session.flush()
    elif user.role != role:
        raise ValueError("A seeded account has a different role from the configured role.")
    return user


async def seed_demo(
    settings: Settings,
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> None:
    """Idempotently create demo users and synthetic patient case records."""

    _validate_settings(settings)
    factory = session_factory or get_session_factory()
    async with factory() as session:
        async with session.begin():
            organization = await session.scalar(
                select(Organization).where(Organization.slug == settings.demo_org_slug)
            )
            if organization is None:
                organization = Organization(
                    name=settings.demo_org_name,
                    slug=settings.demo_org_slug,
                )
                session.add(organization)
                await session.flush()
            await set_tenant_scope(session, organization.id)

            clinician = await _seed_account(
                session,
                organization.id,
                settings.demo_clinician_email,
                "clinician",
                settings.demo_clinician_password,
            )
            await _seed_account(
                session,
                organization.id,
                settings.demo_staff_email,
                "staff",
                settings.demo_staff_password,
            )
            if settings.demo_second_clinician_password:
                await _seed_account(
                    session,
                    organization.id,
                    settings.demo_second_clinician_email,
                    "clinician",
                    settings.demo_second_clinician_password,
                )
            if settings.demo_clinic_admin_password:
                admin = await _seed_account(
                    session,
                    organization.id,
                    settings.demo_clinic_admin_email,
                    "staff",
                    settings.demo_clinic_admin_password,
                )
                if not await team_repository.has_review_admin_grant(
                    session, org_id=organization.id, user_id=admin.id
                ):
                    session.add(ClinicReviewAdmin(org_id=organization.id, user_id=admin.id))
                    if (
                        await team_repository.get_assignment(
                            session,
                            org_id=organization.id,
                            doctor_id=clinician.id,
                            specialty="skin",
                            include_revoked=True,
                        )
                        is None
                    ):
                        await team_repository.grant_assignment(
                            session,
                            org_id=organization.id,
                            doctor_id=clinician.id,
                            specialty="skin",
                            assigned_by=admin.id,
                        )
            sample_cases = (
                (
                    "001",
                    "SYN-DEMO-001",
                    "upper_arm",
                    6.0,
                    3,
                ),
                (
                    "002",
                    "SYN-DEMO-002",
                    "shoulder",
                    9.0,
                    2,
                ),
            )
            for suffix, patient_label, body_site, size_mm, duration_weeks in sample_cases:
                patient_id = uuid5(organization.id, f"demo-patient-{suffix}")
                patient = await session.scalar(
                    select(Patient).where(
                        Patient.org_id == organization.id,
                        Patient.id == patient_id,
                    )
                )
                if patient is None:
                    patient = Patient(
                        id=patient_id,
                        org_id=organization.id,
                        display_label=patient_label,
                    )
                    session.add(patient)
                    await session.flush()
                    session.add(
                        AuditEvent(
                            org_id=organization.id,
                            actor_id=clinician.id,
                            action="patient.create",
                            entity_type="patient",
                            entity_id=patient.id,
                            request_id="demo-seed",
                        )
                    )

                case_id = uuid5(organization.id, f"demo-case-{suffix}")
                case = await session.scalar(
                    select(Case).where(Case.org_id == organization.id, Case.id == case_id)
                )
                if case is None:
                    case = Case(
                        id=case_id,
                        org_id=organization.id,
                        patient_id=patient.id,
                        module_code="skin",
                        created_by=clinician.id,
                        status="draft",
                        metadata_json={
                            "demo_label": f"Synthetic example {suffix}",
                            "body_site": body_site,
                            "lesion_size_mm": size_mm,
                            "symptom_duration_weeks": duration_weeks,
                        },
                        clinical_notes="Synthetic demonstration record; not patient data.",
                    )
                    session.add(case)
                    await session.flush()
                    session.add(
                        AuditEvent(
                            org_id=organization.id,
                            actor_id=clinician.id,
                            action="case.create",
                            entity_type="case",
                            entity_id=case.id,
                            request_id="demo-seed",
                        )
                    )
    print("Demo accounts and synthetic case records are ready.")


def main() -> None:
    """Run the idempotent demo seed command."""

    async def run() -> None:
        try:
            await seed_demo(get_settings())
        finally:
            await get_engine().dispose()

    asyncio.run(run())


if __name__ == "__main__":
    main()
