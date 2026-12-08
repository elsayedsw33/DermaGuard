"""Tenant-scoped persistence operations for patient cases and reviews."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Row, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth import Organization
from app.models.cases import AuditEvent, Case, CaseImage, Patient, Prediction, Review


async def create_audit_event(
    session: AsyncSession,
    *,
    org_id: UUID,
    actor_id: UUID,
    action: str,
    entity_type: str,
    entity_id: UUID,
    request_id: str | None,
    ip_address: str | None,
    user_agent: str | None,
) -> AuditEvent:
    """Append one audit entry in the same transaction as its sensitive action."""

    event = AuditEvent(
        org_id=org_id,
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        request_id=request_id,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    session.add(event)
    await session.flush()
    return event


async def create_patient(
    session: AsyncSession,
    *,
    org_id: UUID,
    display_label: str,
    display_name: str | None = None,
    module_code: str | None = None,
    patient_id: UUID | None = None,
) -> Patient:
    patient = Patient(
        org_id=org_id,
        display_label=display_label,
        display_name=display_name,
        module_code=module_code,
    )
    if patient_id is not None:
        patient.id = patient_id
    session.add(patient)
    await session.flush()
    return patient


async def get_patient(session: AsyncSession, *, org_id: UUID, patient_id: UUID) -> Patient | None:
    result = await session.scalars(
        select(Patient).where(Patient.org_id == org_id, Patient.id == patient_id)
    )
    return result.one_or_none()


async def list_demo_patients(
    session: AsyncSession,
    *,
    org_id: UUID,
    module_code: str | None = None,
    legacy_module: str | None = None,
) -> list[Patient]:
    statement = (
        select(Patient)
        .where(
            Patient.org_id == org_id,
            Patient.archived_at.is_(None),
            Patient.display_label.startswith("SYN-"),
        )
        .order_by(
            func.lower(func.coalesce(Patient.display_name, Patient.display_label)), Patient.id
        )
    )
    if module_code is not None:
        has_visit = (
            select(Case.id)
            .where(
                Case.org_id == org_id,
                Case.patient_id == Patient.id,
                Case.module_code == module_code,
            )
            .exists()
        )
        in_specialty = Patient.module_code == module_code
        if module_code == legacy_module:
            in_specialty = or_(
                in_specialty, and_(Patient.module_code.is_(None), Patient.display_name.is_(None))
            )
        statement = statement.where(or_(in_specialty, has_visit))
    result = await session.scalars(statement)
    return list(result.all())


async def create_case(
    session: AsyncSession,
    *,
    org_id: UUID,
    patient_id: UUID,
    created_by: UUID,
    module_code: str,
    metadata: dict[str, object],
    clinical_notes: str | None,
    case_id: UUID | None = None,
    status: str = "draft",
) -> Case:
    case = Case(
        org_id=org_id,
        patient_id=patient_id,
        created_by=created_by,
        module_code=module_code,
        metadata_json=metadata,
        clinical_notes=clinical_notes,
        status=status,
    )
    if case_id is not None:
        case.id = case_id
    session.add(case)
    await session.flush()
    return case


async def count_clinic_photos(session: AsyncSession, *, org_id: UUID) -> int:
    count = await session.scalar(
        select(func.count(CaseImage.id)).where(
            CaseImage.org_id == org_id, CaseImage.kind == "photo"
        )
    )
    return int(count or 0)


async def lock_clinic_photo_quota(session: AsyncSession, *, org_id: UUID) -> None:
    await session.execute(
        select(Organization.id).where(Organization.id == org_id).with_for_update()
    )


async def save_case_image(
    session: AsyncSession,
    *,
    org_id: UUID,
    case_id: UUID,
    storage_key: str,
    sha256: str,
    width: int,
    height: int,
    size_bytes: int,
    mime: str,
    queue_prediction: bool,
) -> None:
    image = CaseImage(
        org_id=org_id,
        case_id=case_id,
        storage_key=storage_key,
        sha256=sha256,
        width=width,
        height=height,
        size_bytes=size_bytes,
        mime=mime,
    )
    session.add(image)
    if queue_prediction:
        await session.flush()
        session.add(Prediction(org_id=org_id, case_id=case_id, image_id=image.id, status="queued"))


async def get_case(
    session: AsyncSession, *, org_id: UUID, case_id: UUID, lock: bool = False
) -> Case | None:
    statement = select(Case).where(Case.org_id == org_id, Case.id == case_id)
    if lock:
        statement = statement.with_for_update()
    result = await session.scalars(statement)
    return result.one_or_none()


async def list_cases(
    session: AsyncSession, *, org_id: UUID, patient_id: UUID | None = None
) -> list[Case]:
    statement = select(Case).where(Case.org_id == org_id)
    if patient_id is not None:
        statement = statement.where(Case.patient_id == patient_id)
    statement = statement.order_by(Case.created_at.desc(), Case.id.desc())
    result = await session.scalars(statement)
    return list(result.all())


async def list_demo_case_history(
    session: AsyncSession, *, org_id: UUID, module_code: str
) -> list[Row[tuple[UUID, UUID, str, str | None, str, datetime]]]:
    result = await session.execute(
        select(
            Case.id,
            Case.patient_id,
            Patient.display_label.label("patient_reference"),
            Patient.display_name,
            Case.status,
            Case.created_at,
        )
        .join(Patient, and_(Patient.id == Case.patient_id, Patient.org_id == Case.org_id))
        .where(
            Case.org_id == org_id,
            Case.module_code == module_code,
            Patient.display_label.startswith("SYN-"),
        )
        .order_by(Case.created_at.desc(), Case.id.desc())
    )
    return list(result.all())


async def list_case_images(
    session: AsyncSession, *, org_id: UUID, case_id: UUID
) -> list[CaseImage]:
    result = await session.scalars(
        select(CaseImage)
        .where(CaseImage.org_id == org_id, CaseImage.case_id == case_id)
        .order_by(CaseImage.created_at, CaseImage.id)
    )
    return list(result.all())


async def get_case_image(
    session: AsyncSession, *, org_id: UUID, case_id: UUID, image_id: UUID
) -> CaseImage | None:
    result = await session.scalars(
        select(CaseImage).where(
            CaseImage.org_id == org_id, CaseImage.case_id == case_id, CaseImage.id == image_id
        )
    )
    return result.one_or_none()


async def lock_queued_prediction(
    session: AsyncSession, *, org_id: UUID, module_codes: tuple[str, ...]
) -> tuple[Case, Prediction] | None:
    """Only one worker holds a pending case and its prediction until commit."""

    result = await session.execute(
        select(Case, Prediction)
        .join(Prediction, and_(Prediction.org_id == Case.org_id, Prediction.case_id == Case.id))
        .where(
            Case.org_id == org_id,
            Case.module_code.in_(module_codes),
            Case.status == "processing",
            Prediction.status == "queued",
        )
        .order_by(Prediction.created_at, Prediction.id)
        .limit(1)
        .with_for_update(of=(Case, Prediction), skip_locked=True)
    )
    row = result.tuples().one_or_none()
    return (row[0], row[1]) if row is not None else None


async def list_predictions(
    session: AsyncSession, *, org_id: UUID, case_id: UUID
) -> list[Prediction]:
    result = await session.scalars(
        select(Prediction)
        .where(Prediction.org_id == org_id, Prediction.case_id == case_id)
        .order_by(Prediction.created_at, Prediction.id)
    )
    return list(result.all())


async def get_prediction(
    session: AsyncSession, *, org_id: UUID, case_id: UUID, prediction_id: UUID
) -> Prediction | None:
    result = await session.scalars(
        select(Prediction).where(
            Prediction.org_id == org_id,
            Prediction.case_id == case_id,
            Prediction.id == prediction_id,
        )
    )
    return result.one_or_none()


async def get_review(session: AsyncSession, *, org_id: UUID, case_id: UUID) -> Review | None:
    result = await session.scalars(
        select(Review).where(Review.org_id == org_id, Review.case_id == case_id)
    )
    return result.one_or_none()


async def create_review(
    session: AsyncSession,
    *,
    org_id: UUID,
    case_id: UUID,
    prediction_id: UUID | None,
    reviewer_id: UUID,
    decision: str,
    final_diagnosis: str | None,
    comments: str | None,
    histopathology_result: str | None,
    reviewed_at: datetime,
) -> Review:
    review = Review(
        org_id=org_id,
        case_id=case_id,
        prediction_id=prediction_id,
        reviewer_id=reviewer_id,
        decision=decision,
        final_diagnosis=final_diagnosis,
        comments=comments,
        histopathology_result=histopathology_result,
        reviewed_at=reviewed_at,
    )
    session.add(review)
    await session.flush()
    return review
