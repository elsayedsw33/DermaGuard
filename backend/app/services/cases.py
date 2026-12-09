"""Business rules for tenant-owned cases and clinician review."""

import asyncio
import json
from datetime import UTC, date, datetime
from functools import lru_cache
from hashlib import sha256
from importlib.resources import files
from math import isfinite
from pathlib import Path
from uuid import UUID, uuid5

from fastapi import Request
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import ApiProblemError
from app.ml.adapters.raster import ImageValidationError, SanitizedImage
from app.ml.registry import read_module_manifest
from app.models.cases import Case, CaseImage, Patient, Prediction, Review
from app.repositories import cases as repository
from app.repositories import clinic_team as team_repository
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
    DemoVisitDetails,
    PatientSummary,
    PatientTimeline,
    PatientVisit,
    VisitNotes,
    VisitNotesUpdate,
)
from app.services import clinic_team as clinic_service
from app.services import images as image_service
from app.services.auth import AuthenticatedUser, set_tenant_scope
from app.storage.s3 import StorageUnavailableError

_DEMO_MODULE = "skin"
_DEMO_SAMPLES: tuple[DemoSampleId, ...] = ("01", "02")
_DEMO_IMAGE_DIR = Path(__file__).resolve().parents[3] / "docs" / "demo" / "images"
_LEGACY_PATIENT_NAMES = {"SYN-DEMO-001": "Lina Farid", "SYN-DEMO-002": "Omar Selim"}
_INTAKE_VISIT_DIGEST = "_intake_visit_digest"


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
    specialty: DemoSpecialty | None,
    submission: DemoPatientCreate,
) -> PatientSummary:
    await set_tenant_scope(session, user.org_id)
    patient_id = uuid5(
        user.org_id, f"demo-patient:{specialty or 'clinic'}:{user.id}:{submission.submission_id}"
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


async def list_clinic_demo_patients(
    session: AsyncSession, *, user: AuthenticatedUser, request: Request
) -> list[PatientSummary]:
    await set_tenant_scope(session, user.org_id)
    patients = await repository.list_demo_patients(session, org_id=user.org_id)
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
    return [patient_summary(patient) for patient in patients]


def case_metadata(case: Case) -> dict[str, object]:
    metadata = dict(case.metadata_json)
    visit = metadata.get("visit")
    if isinstance(visit, dict) and _INTAKE_VISIT_DIGEST in visit:
        visible_visit = {
            name: value for name, value in visit.items() if name != _INTAKE_VISIT_DIGEST
        }
        if visible_visit:
            metadata["visit"] = visible_visit
        else:
            metadata.pop("visit")
    return metadata


def _visit_details(case: Case) -> DemoVisitDetails | None:
    visit = case_metadata(case).get("visit")
    try:
        return DemoVisitDetails.model_validate(visit) if visit else None
    except ValidationError:
        # Older records may contain metadata saved before visit validation existed.
        return None


def _visit_digest(visit: object) -> str:
    return sha256(json.dumps(visit, sort_keys=True).encode()).hexdigest()


def _matches_intake_metadata(case: Case, metadata: dict[str, object]) -> bool:
    saved = dict(case.metadata_json)
    saved_visit = saved.get("visit")
    if not isinstance(saved_visit, dict) or _INTAKE_VISIT_DIGEST not in saved_visit:
        return saved == metadata
    submitted = dict(metadata)
    submitted_visit = submitted.pop("visit", None)
    saved.pop("visit")
    return saved == submitted and saved_visit[_INTAKE_VISIT_DIGEST] == _visit_digest(
        submitted_visit
    )


def _visit_order(visit: PatientVisit) -> tuple[date, datetime]:
    visit_date = visit.visit.visit_date if visit.visit else None
    return visit_date or visit.created_at.date(), visit.created_at


async def clinic_patient_timeline(
    session: AsyncSession, *, user: AuthenticatedUser, request: Request, patient_id: UUID
) -> PatientTimeline:
    await set_tenant_scope(session, user.org_id)
    patient = await repository.get_patient(session, org_id=user.org_id, patient_id=patient_id)
    if patient is None or not patient.display_label.startswith("SYN-"):
        raise ApiProblemError(404)
    cases = await repository.list_cases(session, org_id=user.org_id, patient_id=patient.id)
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
        action="case.list",
        entity_type="patient",
        entity_id=patient.id,
    )
    await session.commit()
    visits = [
        PatientVisit(
            id=case.id,
            module_code=case.module_code,
            status=case.status,  # type: ignore[arg-type]
            created_at=case.created_at,
            visit=_visit_details(case),
        )
        for case in cases
    ]
    return PatientTimeline(
        patient=patient_summary(patient), visits=sorted(visits, key=_visit_order, reverse=True)
    )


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
    if patient is None or patient.archived_at is not None:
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


@lru_cache(maxsize=8)
def _demo_metadata_schema(module_code: str) -> DemoMetadataSchema:
    raw_schema = (
        files(f"app.ml.modules.{module_code}").joinpath("schema.json").read_text(encoding="utf-8")
    )
    properties = json.loads(raw_schema)["properties"]
    fields = read_module_manifest(module_code).get("demo_metadata_fields", list(properties))
    if not isinstance(fields, list):
        raise RuntimeError("Diagnostic module metadata fields are invalid.")
    return DemoMetadataSchema.model_validate(
        {"properties": {key: properties[key] for key in fields}}
    )


def _validate_demo_metadata(metadata: dict[str, object], module_code: str) -> None:
    if not metadata:
        return
    properties = _demo_metadata_schema(module_code).properties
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
    settings: Settings,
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
    image_input = image_service.demo_image_input(specialty, settings)
    available_photos = None
    if image_input is not None and settings.demo_photo_limit is not None:
        used = await repository.count_clinic_photos(session, org_id=user.org_id)
        available_photos = max(0, settings.demo_photo_limit - used)
    await session.commit()
    return DemoCaseOptions(
        patients=[patient_summary(patient) for patient in patients],
        sample_ids=list(_DEMO_SAMPLES) if specialty == _DEMO_MODULE else [],
        metadata_schema=_demo_metadata_schema(specialty)
        if image_input is not None
        else DemoMetadataSchema(properties={}),
        max_photo_bytes=image_input.max_bytes if image_input else 0,
        image_mime_types=image_input.mime_types if image_input else [],
        image_required=bool(
            image_input and image_input.required_for_paid_demo and settings.demo_models_enabled
        ),
        photo_slots_remaining=available_photos,
        model_predictions_enabled=image_input is not None and settings.demo_models_enabled,
    )


def demo_photo_max_bytes(specialty: DemoSpecialty, settings: Settings) -> int:
    image_input = image_service.demo_image_input(specialty, settings)
    if image_input is None:
        raise ApiProblemError(404)
    return image_input.max_bytes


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
        or not _matches_intake_metadata(case, metadata)
        or [image.sha256 for image in images] != ([sha256] if sha256 else [])
    ):
        raise ApiProblemError(409)
    return case


async def _prepare_demo_photo(
    submission: DemoCaseIntake, photo: bytes | None, *, specialty: DemoSpecialty
) -> SanitizedImage:
    if isinstance(submission, DemoCaseSubmission):
        sample_path = _DEMO_IMAGE_DIR / f"synthetic-lesion-example-{submission.sample_id}.png"
        try:
            contents = await asyncio.to_thread(sample_path.read_bytes)
            return await image_service.prepare_case_image(contents, module_code=specialty)
        except (OSError, ImageValidationError) as exc:
            raise ApiProblemError(503) from exc
    if photo is None:
        raise ApiProblemError(422)
    try:
        return await image_service.prepare_case_image(photo, module_code=specialty)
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
    image_input = image_service.demo_image_input(specialty, settings)
    has_sample = isinstance(submission, DemoCaseSubmission)
    has_photo = photo is not None or has_sample
    if (image_input is None and (metadata or has_photo)) or (
        has_sample and specialty != _DEMO_MODULE
    ):
        raise ApiProblemError(422)
    _validate_demo_metadata(metadata, specialty)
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
    ):
        raise ApiProblemError(404)

    image_required = (
        image_input is not None
        and image_input.required_for_paid_demo
        and settings.demo_models_enabled
    )
    image = (
        await _prepare_demo_photo(submission, photo, specialty=specialty)
        if has_photo or image_required
        else None
    )
    queue_prediction = image is not None and settings.demo_models_enabled
    photo_limit = settings.demo_photo_limit if image is not None else None
    sha256 = image.sha256 if image else None

    namespace = "demo-intake" if specialty == _DEMO_MODULE else f"demo-record:{specialty}"
    case_id = uuid5(user.org_id, f"{namespace}:{user.id}:{submission.submission_id}")
    if photo_limit is not None:
        await repository.lock_clinic_photo_quota(session, org_id=user.org_id)
    existing = await repository.get_case(session, org_id=user.org_id, case_id=case_id)
    if existing is not None:
        return await _check_demo_replay(
            session, case=existing, patient_id=patient.id, metadata=metadata, sha256=sha256
        )
    if (
        photo_limit is not None
        and await repository.count_clinic_photos(session, org_id=user.org_id) >= photo_limit
    ):
        raise ApiProblemError(409, problem_type="urn:dermaguard:photo-limit")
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
            status="processing" if queue_prediction else "draft",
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
        await repository.save_case_image(
            session,
            org_id=user.org_id,
            case_id=case.id,
            storage_key=image.storage_key,
            sha256=image.sha256,
            width=image.width,
            height=image.height,
            size_bytes=image.size_bytes,
            mime=image.mime,
            queue_prediction=queue_prediction,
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
        session, org_id=user.org_id, module_code=specialty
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


async def _assigned_doctor(
    session: AsyncSession, *, user: AuthenticatedUser, case: Case, lock: bool = False
) -> bool:
    return user.role == "clinician" and (
        await team_repository.get_assignment(
            session, org_id=user.org_id, doctor_id=user.id, specialty=case.module_code, lock=lock
        )
        is not None
    )


async def get_case_detail(
    session: AsyncSession,
    *,
    user: AuthenticatedUser,
    request: Request,
    case_id: UUID,
    specialty: DemoSpecialty | None = None,
) -> tuple[Case, Patient, list[CaseImage], list[Prediction], Review | None, bool, bool]:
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
    prediction_ready = case.status in {"draft", "awaiting_review"} and any(
        item.status == "completed" for item in predictions
    )
    assigned = await _assigned_doctor(session, user=user, case=case)
    can_review = (
        assigned
        and review is None
        and (prediction_ready or _is_record_only_review(case, predictions))
    )
    can_edit_visit_notes = assigned and case.status != "archived"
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
    return case, patient, images, predictions, review, can_review, can_edit_visit_notes


async def archive_case(
    session: AsyncSession, *, user: AuthenticatedUser, request: Request, case_id: UUID
) -> None:
    if not await clinic_service.has_admin_access(session, user=user):
        raise ApiProblemError(403)
    case = await repository.get_case(session, org_id=user.org_id, case_id=case_id, lock=True)
    if case is None:
        raise ApiProblemError(404)
    if case.status == "archived":
        return
    if case.status == "processing":
        raise ApiProblemError(409, problem_type="urn:dermaguard:case-processing")

    case.status = "archived"
    await _audit(
        session,
        user=user,
        request=request,
        action="case.archive",
        entity_type="case",
        entity_id=case.id,
    )
    await session.commit()


async def update_visit_notes(
    session: AsyncSession,
    *,
    user: AuthenticatedUser,
    request: Request,
    case_id: UUID,
    change: VisitNotesUpdate,
) -> VisitNotes:
    await set_tenant_scope(session, user.org_id)
    case = await repository.get_case(session, org_id=user.org_id, case_id=case_id, lock=True)
    if case is None:
        raise ApiProblemError(404)
    if not await _assigned_doctor(session, user=user, case=case, lock=True):
        raise ApiProblemError(403)
    if case.status == "archived":
        raise ApiProblemError(409)

    current_visit = _visit_details(case) or DemoVisitDetails()
    current = VisitNotes(summary=current_visit.summary, prescription=current_visit.prescription)
    if current == change.notes:
        return current
    if current != change.previous:
        raise ApiProblemError(409, problem_type="urn:dermaguard:visit-notes-conflict")

    original_visit = case.metadata_json.get("visit")
    visit = dict(original_visit) if isinstance(original_visit, dict) else {}
    # A retry of the original case submission still checks the intake data.
    if _INTAKE_VISIT_DIGEST not in visit:
        visit[_INTAKE_VISIT_DIGEST] = _visit_digest(original_visit)
    for name, value in change.notes.model_dump().items():
        if value is None:
            visit.pop(name, None)
        else:
            visit[name] = value
    case.metadata_json = {**case.metadata_json, "visit": visit}
    await _audit(
        session,
        user=user,
        request=request,
        action="case.visit_notes.update",
        entity_type="case",
        entity_id=case.id,
    )
    await session.commit()
    return change.notes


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


def _is_record_only_review(case: Case, predictions: list[Prediction]) -> bool:
    return not predictions and case.status == "draft"


async def submit_review(
    session: AsyncSession,
    *,
    user: AuthenticatedUser,
    request: Request,
    case_id: UUID,
    prediction_id: UUID | None,
    decision: str,
    final_diagnosis: str | None,
    comments: str | None,
    histopathology_result: str | None,
) -> Review:
    await set_tenant_scope(session, user.org_id)
    case = await repository.get_case(session, org_id=user.org_id, case_id=case_id, lock=True)
    if case is None:
        raise ApiProblemError(404)
    if not await _assigned_doctor(session, user=user, case=case, lock=True):
        raise ApiProblemError(403)
    existing_review = await repository.get_review(session, org_id=user.org_id, case_id=case_id)
    if existing_review is not None:
        raise ApiProblemError(409)
    if prediction_id is not None:
        prediction = await repository.get_prediction(
            session, org_id=user.org_id, case_id=case_id, prediction_id=prediction_id
        )
        if (
            prediction is None
            or prediction.status != "completed"
            or case.status not in {"draft", "awaiting_review"}
        ):
            raise ApiProblemError(404)
    elif decision not in {"accept", "decline"} or not _is_record_only_review(
        case, await repository.list_predictions(session, org_id=user.org_id, case_id=case_id)
    ):
        raise ApiProblemError(422)
    review = await repository.create_review(
        session,
        org_id=user.org_id,
        case_id=case_id,
        prediction_id=prediction_id,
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
