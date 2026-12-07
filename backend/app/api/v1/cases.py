"""Minimal tenant-scoped patient case and clinician review endpoints."""

from collections.abc import AsyncGenerator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from app.api.dependencies import get_current_user, require_roles
from app.core.config import Settings
from app.core.errors import ApiProblemError
from app.db.session import get_session
from app.models.cases import Case, CaseImage, Patient, Prediction, Review
from app.schemas.cases import (
    CaseCreate,
    CaseDetail,
    CaseHistoryEntry,
    CaseImageUrl,
    CaseSummary,
    DemoCaseIntake,
    DemoCaseOptions,
    DemoCaseSubmission,
    DemoPatientCreate,
    DemoSpecialty,
    ImageMetadataSummary,
    PatientCreate,
    PatientSummary,
    PredictionDetails,
    PredictionSummary,
    ReviewCreate,
    ReviewSummary,
)
from app.services import cases as case_service
from app.services.auth import AuthenticatedUser

router = APIRouter(tags=["cases"])


def _demo_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    if settings.app_env not in {"development", "test"}:
        raise ApiProblemError(404)
    return settings


def _case_summary(case: Case) -> CaseSummary:
    return CaseSummary(
        id=case.id,
        patient_id=case.patient_id,
        module_code=case.module_code,
        status=case.status,  # type: ignore[arg-type]
        created_at=case.created_at,
    )


@router.get("/demo/cases/options", response_model=DemoCaseOptions)
async def demo_case_options(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[AuthenticatedUser, Depends(require_roles("clinician", "staff"))],
    settings: Annotated[Settings, Depends(_demo_settings)],
    specialty: DemoSpecialty = "skin",
) -> DemoCaseOptions:
    return await case_service.demo_case_options(
        session, user=user, request=request, specialty=specialty
    )


@router.get("/demo/cases/history", response_model=list[CaseHistoryEntry])
async def demo_case_history(
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[AuthenticatedUser, Depends(require_roles("clinician", "staff"))],
    settings: Annotated[Settings, Depends(_demo_settings)],
    specialty: DemoSpecialty = "skin",
) -> list[CaseHistoryEntry]:
    """List the current clinic's synthetic case history, latest first."""

    response.headers["Cache-Control"] = "private, no-store"
    return await case_service.demo_case_history(
        session, user=user, request=request, specialty=specialty
    )


@router.post(
    "/demo/specialties/{specialty}/patients",
    response_model=PatientSummary,
    status_code=status.HTTP_201_CREATED,
)
async def create_named_demo_patient(
    specialty: DemoSpecialty,
    body: DemoPatientCreate,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[AuthenticatedUser, Depends(require_roles("clinician", "staff"))],
    settings: Annotated[Settings, Depends(_demo_settings)],
) -> PatientSummary:
    return await case_service.create_named_demo_patient(
        session, user=user, request=request, specialty=specialty, submission=body
    )


@router.post(
    "/demo/specialties/{specialty}/cases",
    response_model=CaseSummary,
    status_code=status.HTTP_201_CREATED,
)
async def create_demo_record_case(
    specialty: DemoSpecialty,
    body: DemoCaseIntake,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[AuthenticatedUser, Depends(require_roles("clinician", "staff"))],
    settings: Annotated[Settings, Depends(_demo_settings)],
) -> CaseSummary:
    case = await case_service.submit_demo_case(
        session, user=user, request=request, settings=settings, submission=body, specialty=specialty
    )
    return _case_summary(case)


@router.post("/demo/cases", response_model=CaseSummary, status_code=status.HTTP_201_CREATED)
async def submit_demo_case(
    body: DemoCaseSubmission,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[AuthenticatedUser, Depends(require_roles("clinician", "staff"))],
    settings: Annotated[Settings, Depends(_demo_settings)],
) -> CaseSummary:
    case = await case_service.submit_demo_case(
        session, user=user, request=request, settings=settings, submission=body
    )
    return _case_summary(case)


async def _bounded_photo_stream(request: Request, limit: int) -> AsyncGenerator[bytes, None]:
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise ApiProblemError(413)
        yield chunk


@router.post(
    "/demo/cases/photo",
    response_model=CaseSummary,
    status_code=status.HTTP_201_CREATED,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["submission", "photo"],
                        "properties": {
                            "submission": {
                                "type": "string",
                                "description": "DemoCaseIntake encoded as JSON",
                            },
                            "photo": {"type": "string", "format": "binary"},
                        },
                    }
                }
            },
        }
    },
)
async def upload_demo_case_photo(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[AuthenticatedUser, Depends(require_roles("clinician", "staff"))],
    settings: Annotated[Settings, Depends(_demo_settings)],
) -> CaseSummary:
    """Receive one synthetic photo and queue it in the signed-in clinic."""
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != (
        "multipart/form-data"
    ):
        raise ApiProblemError(415)
    max_photo_bytes = case_service.demo_photo_max_bytes()
    form_overhead = 16 * 1024
    parser = MultiPartParser(
        request.headers,
        _bounded_photo_stream(request, max_photo_bytes + form_overhead),
        max_files=1,
        max_fields=1,
        max_part_size=form_overhead,
    )
    try:
        form = await parser.parse()
    except MultiPartException as exc:
        raise ApiProblemError(422) from exc
    try:
        raw = form.get("submission")
        photo = form.get("photo")
        if not isinstance(raw, str) or not isinstance(photo, UploadFile):
            raise ApiProblemError(422)
        try:
            submission = DemoCaseIntake.model_validate_json(raw)
        except ValidationError as exc:
            raise ApiProblemError(422) from exc
        contents = await photo.read(max_photo_bytes + 1)
        if len(contents) > max_photo_bytes:
            raise ApiProblemError(413)
    finally:
        await form.close()
    case = await case_service.submit_demo_case(
        session,
        user=user,
        request=request,
        settings=settings,
        submission=submission,
        photo=contents,
    )
    return _case_summary(case)


def _review_summary(review: Review) -> ReviewSummary:
    return ReviewSummary(
        id=review.id,
        prediction_id=review.prediction_id,
        reviewer_id=review.reviewer_id,
        decision=review.decision,  # type: ignore[arg-type]
        final_diagnosis=review.final_diagnosis,
        comments=review.comments,
        histopathology_result=review.histopathology_result,
        reviewed_at=review.reviewed_at,
    )


def _prediction_summary(prediction: Prediction) -> PredictionSummary:
    return PredictionSummary(
        id=prediction.id,
        image_id=prediction.image_id,
        status=prediction.status,  # type: ignore[arg-type]
        model_version=prediction.model_version,
        model_sha256=prediction.model_sha256,
        input_sha256=prediction.input_sha256,
        probabilities=prediction.probabilities,
        top3=prediction.top3,
        details=PredictionDetails.model_validate(prediction.details)
        if prediction.details
        else None,
        needs_specialist=prediction.needs_specialist,
        heatmap_available=prediction.heatmap_key is not None,
        inference_ms=prediction.inference_ms,
        completed_at=prediction.completed_at,
    )


def _image_summary(image: CaseImage) -> ImageMetadataSummary:
    return ImageMetadataSummary(
        id=image.id,
        kind=image.kind,
        sha256=image.sha256,
        width=image.width,
        height=image.height,
        size_bytes=image.size_bytes,
        mime=image.mime,
        created_at=image.created_at,
    )


def _case_detail(
    case: Case,
    patient: Patient,
    images: list[CaseImage],
    predictions: list[Prediction],
    review: Review | None,
) -> CaseDetail:
    return CaseDetail(
        id=case.id,
        patient=case_service.patient_summary(patient),
        module_code=case.module_code,
        status=case.status,  # type: ignore[arg-type]
        metadata=case.metadata_json,
        clinical_notes=case.clinical_notes,
        created_by=case.created_by,
        created_at=case.created_at,
        images=[_image_summary(image) for image in images],
        predictions=[_prediction_summary(prediction) for prediction in predictions],
        review=_review_summary(review) if review else None,
    )


@router.post("/patients", response_model=PatientSummary, status_code=status.HTTP_201_CREATED)
async def create_patient(
    body: PatientCreate,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> PatientSummary:
    """Create a synthetic patient reference for the demo clinic."""

    patient = await case_service.create_patient(
        session, user=user, request=request, display_label=body.display_label
    )
    return case_service.patient_summary(patient)


@router.post("/cases", response_model=CaseSummary, status_code=status.HTTP_201_CREATED)
async def create_case(
    body: CaseCreate,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> CaseSummary:
    """Create a case only for a patient in the signed-in user's clinic."""

    case = await case_service.create_case(
        session,
        user=user,
        request=request,
        patient_id=body.patient_id,
        module_code=body.module_code,
        metadata=body.metadata,
        clinical_notes=body.clinical_notes,
    )
    return _case_summary(case)


@router.get("/cases", response_model=list[CaseSummary])
async def list_cases(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    patient_id: Annotated[UUID | None, Query()] = None,
) -> list[CaseSummary]:
    """List cases in the current clinic, optionally narrowed to one patient."""

    cases = await case_service.list_cases(
        session, user=user, request=request, patient_id=patient_id
    )
    return [_case_summary(case) for case in cases]


@router.get("/cases/{case_id}", response_model=CaseDetail)
async def get_case(
    case_id: UUID,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    specialty: DemoSpecialty | None = None,
) -> CaseDetail:
    """Read one case and its linked model and review records within the clinic."""

    return _case_detail(
        *await case_service.get_case_detail(
            session, user=user, request=request, case_id=case_id, specialty=specialty
        )
    )


@router.post(
    "/cases/{case_id}/review",
    response_model=ReviewSummary,
    status_code=status.HTTP_201_CREATED,
)
async def submit_review(
    case_id: UUID,
    body: ReviewCreate,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[AuthenticatedUser, Depends(require_roles("clinician"))],
) -> ReviewSummary:
    """Store a clinician decision separately from the model's prediction."""

    review = await case_service.submit_review(
        session,
        user=user,
        request=request,
        case_id=case_id,
        prediction_id=body.prediction_id,
        decision=body.decision,
        final_diagnosis=body.final_diagnosis,
        comments=body.comments,
        histopathology_result=body.histopathology_result,
    )
    return _review_summary(review)


@router.get("/cases/{case_id}/images/{image_id}/url", response_model=CaseImageUrl)
async def get_case_image_url(
    case_id: UUID,
    image_id: UUID,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> CaseImageUrl:
    """Issue a short-lived read URL after verifying the image belongs to this case."""

    settings: Settings = request.app.state.settings
    result = await case_service.get_case_image_url(
        session, user=user, request=request, case_id=case_id, image_id=image_id, settings=settings
    )
    response.headers["Cache-Control"] = "private, no-store"
    return result
