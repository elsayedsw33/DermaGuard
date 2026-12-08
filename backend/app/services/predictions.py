"""Consume durable prediction records in the synthetic demo clinic."""

import asyncio
import logging
from collections.abc import Mapping
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.base import utc_now
from app.ml.base import PredictionResult
from app.ml.registry import read_module_manifest
from app.models.cases import Prediction
from app.repositories import cases as repository
from app.schemas.cases import PredictionDetails, PredictionModelVersion
from app.services import inference as inference_service
from app.services.auth import set_tenant_scope

logger = logging.getLogger("dermaguard.predictions")


def _prediction_details(
    module_code: str, result: PredictionResult, profile: str
) -> PredictionDetails:
    models = read_module_manifest(module_code, profile=profile).get("models")
    stages = list(models) if isinstance(models, Mapping) else list(result.model_versions)
    return PredictionDetails(
        stages=stages,
        model_versions={
            stage: PredictionModelVersion(version=model.version, sha256=model.sha256)
            for stage, model in result.model_versions.items()
        },
        high_risk_alert=result.high_risk_alert,
    )


def _complete(prediction: Prediction, result: PredictionResult, details: PredictionDetails) -> None:
    final_version = tuple(result.model_versions.values())[-1]
    prediction.model_version = final_version.version
    prediction.model_sha256 = final_version.sha256
    prediction.input_sha256 = result.input_sha256
    prediction.probabilities = result.probabilities
    prediction.top3 = result.top3
    prediction.details = details.model_dump(mode="json")
    prediction.needs_specialist = result.needs_specialist
    prediction.inference_ms = result.inference_ms
    prediction.status = "completed"


async def run_next_prediction(
    session: AsyncSession, *, org_id: UUID, settings: Settings, module_code: str | None = None
) -> bool:
    """Work under a row lock so cancellation rolls back the claim with the result."""

    available_modules = settings.demo_image_modules
    if not settings.demo_models_enabled or (
        module_code is not None and module_code not in available_modules
    ):
        return False
    async with session.begin():
        await set_tenant_scope(session, org_id)
        pending = await repository.lock_queued_prediction(
            session,
            org_id=org_id,
            module_codes=(module_code,) if module_code else available_modules,
        )
        if pending is None:
            return False
        case, prediction = pending
        image = (
            await repository.get_case_image(
                session, org_id=org_id, case_id=case.id, image_id=prediction.image_id
            )
            if prediction.image_id is not None
            else None
        )
        try:
            if image is None:
                raise ValueError("The queued prediction has no matching case image.")
            model_metadata = dict(case.metadata_json)
            model_metadata.pop("visit", None)
            result = await inference_service.predict_stored_image(
                case.module_code, image=image, metadata=model_metadata, settings=settings
            )
            details = await asyncio.to_thread(
                _prediction_details, case.module_code, result, settings.demo_prediction_profile
            )
            if not details.model_versions:
                raise ValueError("The prediction result does not identify a model version.")
        except Exception as exc:
            logger.warning(
                "prediction_failed",
                extra={"exception_type": type(exc).__name__},
            )
            prediction.status = "failed"
            case.status = "draft"
        else:
            _complete(prediction, result, details)
            case.status = "awaiting_review"
        prediction.completed_at = utc_now()
    return True
