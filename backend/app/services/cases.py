"""Business rules for tenant-owned cases and clinician review."""

import asyncio
import json
from datetime import UTC, datetime
from functools import lru_cache
from importlib.resources import files
from math import isfinite
from pathlib import Path
from uuid import UUID, uuid5

from fastapi import Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import ApiProblemError
from app.ml.modules.skin.intake import ImageValidationError, SanitizedSkinImage
from app.models.cases import Case, CaseImage, Patient, Prediction, Review
from app.repositories import cases as repository
from app.schemas.cases import (
    CaseHistoryEntry,
    CaseImageUrl,
    DemoCaseIntake,
    DemoCaseOptions,
    DemoCaseSubmission,
    DemoMetadataSchema,
    DemoPatientCreate,
    DemoSampleId,
    DemoSpecialty,
    PatientSummary,
)
from app.services import images as image_service
from app.services.auth import AuthenticatedUser, set_tenant_scope
from app.storage.s3 import StorageUnavailableError

_DEMO_MODULE = "skin"
_DEMO_SAMPLES: tuple[DemoSampleId, ...] = ("01", "02")
_DEMO_METADATA_FIELDS = ("age", "sex", "lesion_size_mm")
_DEMO_IMAGE_DIR = Path(__file__).resolve().parents[3] / "docs" / "demo" / "images"
_LEGACY_PATIENT_NAMES = {"SYN-DEMO-001": "Lina Farid", "SYN-DEMO-002": "Omar Selim"}


def patient_summary(patient: Patient) -> PatientSummary:
    return PatientSummary(
        id=patient.id,
        display_label=patient.display_label,
        display_name=patient.display_name or _LEGACY_PATIENT_NAMES.get(patient.display_label),
    )


def _audit_context(request: Request) -> tuple[str | None, str | None, str | None]:
    request_id = getattr(request.state, "request_id", None)
    ip_address = request.client.host if request.client else None
    return request_id, ip_address, request.headers.get("user-agent")


async def _audit(
    session: AsyncSession,
    *,
    user: AuthenticatedUser,
    request: Request,
    action: str,
    entity_type: str,
    entity_id: UUID,
) -> None:
    request_id, ip_address, user_agent = _audit_context(request)
    await repository.create_audit_event(
        session,
        org_id=user.org_id,
        actor_id=user.id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        request_id=request_id,
        ip_address=ip_address,
        user_agent=user_agent[:512] if user_agent else None,
    )


async def create_patient(
    session: AsyncSession, *, user: AuthenticatedUser, request: Request, display_label: str
) -> Patient:
    await set_tenant_scope(session, user.org_id)
    patient = await repository.create_patient(
        session, org_id=user.org_id, display_label=display_label
    )
    await _audit(
        session,
        user=user,
        request=request,
        action="patient.create",
        entity_type="patient",
        entity_id=patient.id,
    )
    await session.commit()
    return patient


async def create_named_demo_patient(
    session: AsyncSession,
    *,
    user: AuthenticatedUser,
    request: Request,
    specialty: DemoSpecialty,
    submission: DemoPatientCreate,
) -> PatientSummary:
    await set_tenant_scope(session, user.org_id)
    patient_id = uuid5(
        user.org_id, f"demo-patient:{specialty}:{user.id}:{submission.submission_id}"
    )
    patient = await repository.get_patient(session, org_id=user.org_id, patient_id=patient_id)
    if patient is None:
        try:
            async with session.begin_nested():
                patient = await repository.create_patient(
                    session,
                    org_id=user.org_id,
                    patient_id=patient_id,
                    display_label=f"SYN-{patient_id.hex.upper()}",
                    display_name=submission.display_name,
                    module_code=specialty,
                )
                await _audit(
                    session,
                    user=user,
                    request=request,
                    action="patient.create",
                    entity_type="patient",
                    entity_id=patient.id,
                )
        except IntegrityError:
            patient = await repository.get_patient(
                session, org_id=user.org_id, patient_id=patient_id
            )
            if patient is None:
                raise
    if patient.module_code != specialty or patient.display_name != submission.display_name:
        raise ApiProblemError(409)
    await session.commit()
    return patient_summary(patient)


async def create_case(
    session: AsyncSession,
    *,
    user: AuthenticatedUser,
    request: Request,
    patient_id: UUID,
    module_code: str,
    metadata: dict[str, object],
    clinical_notes: str | None,
) -> Case:
    await set_tenant_scope(session, user.org_id)
    patient = await repository.get_patient(session, org_id=user.org_id, patient_id=patient_id)
    if (
        patient is None
        or patient.archived_at is not None
        or patient.module_code not in {None, module_code}
    ):
        raise ApiProblemError(404)
    await _audit(
        session,
        user=user,
        request=request,
        action="patient.read",
        entity_type="patient",
        entity_id=patient.id,
    )
    case = await repository.create_case(
        session,
        org_id=user.org_id,
        patient_id=patient_id,
        created_by=user.id,
        module_code=module_code,
        metadata=metadata,
        clinical_notes=clinical_notes,
    )
    await _audit(
        session,
        user=user,
        request=request,
        action="case.create",
        entity_type="case",
        entity_id=case.id,
    )
    await session.commit()
    return case


@lru_cache(maxsize=1)
def _demo_metadata_schema() -> DemoMetadataSchema:
    raw_schema = files("app.ml.modules.skin").joinpath("schema.json").read_text(encoding="utf-8")
    properties = json.loads(raw_schema)["properties"]
    return DemoMetadataSchema.model_validate(
        {
            "properties": {name: properties[name] for name in _DEMO_METADATA_FIELDS},
        }
    )


def _validate_demo_metadata(metadata: dict[str, object]) -> None:
    properties = _demo_metadata_schema().properties
    for name, value in metadata.items():
        field = properties.get(name)
        if field is None:
            raise ApiProblemError(422)
        if field.type == "string":
            if not isinstance(value, str) or field.enum is None or value not in field.enum:
                raise ApiProblemError(422)
            continue
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ApiProblemError(422)
        if isinstance(value, float) and (field.type == "integer" or not isfinite(value)):
            raise ApiProblemError(422)
        if (
            (field.minimum is not None and value < field.minimum)
            or (field.maximum is not None and value > field.maximum)
            or (field.exclusiveMinimum is not None and value <= field.exclusiveMinimum)
        ):
            raise ApiProblemError(422)


async def demo_case_options(
    session: AsyncSession,
    *,
    user: AuthenticatedUser,
    request: Request,
    specialty: DemoSpecialty = "skin",
) -> DemoCaseOptions:
    await set_tenant_scope(session, user.org_id)
    patients = await repository.list_demo_patients(
        session, org_id=user.org_id, module_code=specialty, legacy_module=_DEMO_MODULE
    )
    for patient in patients:
        await _audit(
            session,
            user=user,
            request=request,
            action="patient.read",
            entity_type="patient",
            entity_id=patient.id,
        )
    await session.commit()
    return DemoCaseOptions(
        patients=[patient_summary(patient) for patient in patients],
        sample_ids=list(_DEMO_SAMPLES) if specialty == _DEMO_MODULE else [],
        metadata_schema=_demo_metadata_schema()
        if specialty == _DEMO_MODULE
        else DemoMetadataSchema(properties={}),
        max_photo_bytes=demo_photo_max_bytes() if specialty == _DEMO_MODULE else 0,
    )


def demo_photo_max_bytes() -> int:
    return image_service.case_image_max_bytes(_DEMO_MODULE)


async def _check_demo_replay(
    session: AsyncSession,
    *,
    case: Case,
    patient_id: UUID,
    metadata: dict[str, object],
    sha256: str | None,
) -> Case:
    images = await repository.list_case_images(session, org_id=case.org_id, case_id=case.id)
    if (
        case.patient_id != patient_id
        or case.metadata_json != metadata
        or [image.sha256 for image in images] != ([sha256] if sha256 else [])
    ):
        raise ApiProblemError(409)
    return case


async def _prepare_demo_photo(
    submission: DemoCaseIntake, photo: bytes | None
) -> SanitizedSkinImage:
    if isinstance(submission, DemoCaseSubmission):
        sample_path = _DEMO_IMAGE_DIR / f"synthetic-lesion-example-{submission.sample_id}.png"
        try:
            contents = await asyncio.to_thread(sample_path.read_bytes)
            return await image_service.prepare_case_image(contents, module_code=_DEMO_MODULE)
        except (OSError, ImageValidationError) as exc:
            raise ApiProblemError(503) from exc
    if photo is None:
        raise ApiProblemError(422)
    try:
        return await image_service.prepare_case_image(photo, module_code=_DEMO_MODULE)
    except ImageValidationError as exc:
        raise ApiProblemError(415) from exc


async def submit_demo_case(
    session: AsyncSession,
    *,
    user: AuthenticatedUser,
    request: Request,
    settings: Settings,
    submission: DemoCaseIntake,
    photo: bytes | None = None,
    specialty: DemoSpecialty = "skin",
) -> Case:
    """Save a private example and durable pending work in one database transaction."""

    metadata: dict[str, object] = dict(submission.metadata)
    if specialty != _DEMO_MODULE and (
        metadata or photo is not None or isinstance(submission, DemoCaseSubmission)
    ):
        raise ApiProblemError(422)
    _validate_demo_metadata(metadata)
    if submission.visit is not None:
        visit = submission.visit.model_dump(mode="json", exclude_none=True)
        if visit:
            metadata["visit"] = visit
    await set_tenant_scope(session, user.org_id)
    patient = await repository.get_patient(
        session, org_id=user.org_id, patient_id=submission.patient_id
    )
    if (
        patient is None
        or patient.archived_at is not None
        or not patient.display_label.startswith("SYN-")
        or (patient.module_code or _DEMO_MODULE) != specialty
    ):
        raise ApiProblemError(404)

    image = await _prepare_demo_photo(submission, photo) if specialty == _DEMO_MODULE else None
    sha256 = image.sha256 if image else None

    namespace = "demo-intake" if specialty == _DEMO_MODULE else f"demo-record:{specialty}"
    case_id = uuid5(user.org_id, f"{namespace}:{user.id}:{submission.submission_id}")
    existing = await repository.get_case(session, org_id=user.org_id, case_id=case_id)
    if existing is not None:
        return await _check_demo_replay(
            session, case=existing, patient_id=patient.id, metadata=metadata, sha256=sha256
        )
    try:
        case = await repository.create_case(
            session,
            org_id=user.org_id,
            patient_id=patient.id,
            created_by=user.id,
            module_code=specialty,
            metadata=metadata,
            clinical_notes=None,
            case_id=case_id,
            status="processing" if image else "draft",
        )
    except IntegrityError:
        await session.rollback()
        await set_tenant_scope(session, user.org_id)
        existing = await repository.get_case(session, org_id=user.org_id, case_id=case_id)
        if existing is None:
            raise
        return await _check_demo_replay(
            session,
            case=existing,
            patient_id=submission.patient_id,
            metadata=metadata,
            sha256=sha256,
        )

    if image is not None:
        await repository.queue_case_image(
            session,
            org_id=user.org_id,
            case_id=case.id,
            storage_key=image.storage_key,
            sha256=image.sha256,
            width=image.width,
            height=image.height,
            size_bytes=image.size_bytes,
            mime=image.mime,
        )
    await _audit(
        session,
        user=user,
        request=request,
        action="patient.read",
        entity_type="patient",
        entity_id=patient.id,
    )
    await _audit(
        session,
        user=user,
        request=request,
        action="case.create",
        entity_type="case",
        entity_id=case.id,
    )
    if image is not None:
        try:
            await image_service.put_prepared_image(image, settings=settings)
        except StorageUnavailableError as exc:
            await session.rollback()
            raise ApiProblemError(503) from exc

    await session.commit()
    return case


async def list_cases(
    session: AsyncSession,
    *,
    user: AuthenticatedUser,
    request: Request,
    patient_id: UUID | None,
) -> list[Case]:
    await set_tenant_scope(session, user.org_id)
    cases = await repository.list_cases(session, org_id=user.org_id, patient_id=patient_id)
    await _audit(
        session,
        user=user,
        request=request,
        action="case.list",
        entity_type="case_collection",
        entity_id=user.org_id,
    )
    await session.commit()
    return cases


async def demo_case_history(
    session: AsyncSession,
    *,
    user: AuthenticatedUser,
    request: Request,
    specialty: DemoSpecialty = "skin",
) -> list[CaseHistoryEntry]:
    await set_tenant_scope(session, user.org_id)
    rows = await repository.list_demo_case_history(
        session, org_id=user.org_id, module_code=specialty, legacy_module=_DEMO_MODULE
    )
    for patient_id in dict.fromkeys(row.patient_id for row in rows):
        await _audit(
            session,
            user=user,
            request=request,
            action="patient.read",
            entity_type="patient",
            entity_id=patient_id,
        )
    await _audit(
        session,
        user=user,
        request=request,
        action="case.list",
        entity_type="case_collection",
        entity_id=user.org_id,
    )
    await session.commit()
    return [
        CaseHistoryEntry.model_validate(
            dict(
                row._mapping,
                patient_name=row.display_name
                or _LEGACY_PATIENT_NAMES.get(row.patient_reference, row.patient_reference),
            )
        )
        for row in rows
    ]


async def get_case_detail(
    session: AsyncSession,
    *,
    user: AuthenticatedUser,
    request: Request,
    case_id: UUID,
    specialty: DemoSpecialty | None = None,
) -> tuple[Case, Patient, list[CaseImage], list[Prediction], Review | None]:
    await set_tenant_scope(session, user.org_id)
    case = await repository.get_case(session, org_id=user.org_id, case_id=case_id)
    if case is None or (specialty is not None and specialty != case.module_code):
        raise ApiProblemError(404)
    patient = await repository.get_patient(session, org_id=user.org_id, patient_id=case.patient_id)
    if patient is None:
        raise ApiProblemError(404)
    images = await repository.list_case_images(session, org_id=user.org_id, case_id=case.id)
    predictions = await repository.list_predictions(session, org_id=user.org_id, case_id=case.id)
    review = await repository.get_review(session, org_id=user.org_id, case_id=case.id)
    await _audit(
        session,
        user=user,
        request=request,
        action="case.read",
        entity_type="case",
        entity_id=case.id,
    )
    await _audit(
        session,
        user=user,
        request=request,
        action="patient.read",
        entity_type="patient",
        entity_id=patient.id,
    )
    await session.commit()
    return case, patient, images, predictions, review


async def get_case_image_url(
    session: AsyncSession,
    *,
    user: AuthenticatedUser,
    request: Request,
    case_id: UUID,
    image_id: UUID,
    settings: Settings,
) -> CaseImageUrl:
    await set_tenant_scope(session, user.org_id)
    image = await repository.get_case_image(
        session, org_id=user.org_id, case_id=case_id, image_id=image_id
    )
    if image is None:
        raise ApiProblemError(404)
    try:
        url = await image_service.sign_case_image(image, settings=settings)
    except StorageUnavailableError as exc:
        raise ApiProblemError(503) from exc
    await _audit(
        session,
        user=user,
        request=request,
        action="case.read",
        entity_type="case",
        entity_id=case_id,
    )
    await session.commit()
    return CaseImageUrl(url=url, expires_in=settings.signed_url_seconds)


async def submit_review(
    session: AsyncSession,
    *,
    user: AuthenticatedUser,
    request: Request,
    case_id: UUID,
    prediction_id: UUID,
    decision: str,
    final_diagnosis: str | None,
    comments: str | None,
    histopathology_result: str | None,
) -> Review:
    await set_tenant_scope(session, user.org_id)
    case = await repository.get_case(session, org_id=user.org_id, case_id=case_id, lock=True)
    prediction = await repository.get_prediction(
        session,
        org_id=user.org_id,
        case_id=case_id,
        prediction_id=prediction_id,
    )
    if case is None or prediction is None or prediction.status != "completed":
        raise ApiProblemError(404)
    existing_review = await repository.get_review(session, org_id=user.org_id, case_id=case_id)
    if existing_review is not None:
        raise ApiProblemError(409)
    review = await repository.create_review(
        session,
        org_id=user.org_id,
        case_id=case_id,
        prediction_id=prediction.id,
        reviewer_id=user.id,
        decision=decision,
        final_diagnosis=final_diagnosis.strip() if final_diagnosis else None,
        comments=comments.strip() if comments else None,
        histopathology_result=histopathology_result,
        reviewed_at=datetime.now(UTC),
    )
    case.status = "reviewed"
    await _audit(
        session,
        user=user,
        request=request,
        action="review.submit",
        entity_type="review",
        entity_id=review.id,
    )
    await session.commit()
    return review
