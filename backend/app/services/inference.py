"""Application service for manifest-selected diagnostic modules."""

import asyncio
from collections.abc import Mapping
from io import BytesIO

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from app.core.config import Settings, get_settings
from app.ml.base import PredictionResult
from app.ml.registry import get_predictor
from app.models.cases import CaseImage
from app.services import images as image_service


async def predict(
    module_code: str,
    *,
    image: object,
    metadata: Mapping[str, object],
    settings: Settings | None = None,
) -> PredictionResult:
    """Run the selected module outside the event loop using its cached predictor."""

    config = settings or get_settings()
    predictor = await asyncio.to_thread(
        get_predictor,
        module_code,
        models_dir=config.models_dir,
        profile=config.demo_prediction_profile,
    )
    return await predictor.predict_async(image, metadata)


def _decode_photo(contents: bytes) -> NDArray[np.uint8]:
    with Image.open(BytesIO(contents)) as source:
        return np.asarray(source.convert("RGB"), dtype=np.uint8)


async def predict_stored_image(
    module_code: str, *, image: CaseImage, metadata: Mapping[str, object], settings: Settings
) -> PredictionResult:
    if image.kind != "photo":
        raise ValueError("Only validated photos are supported by the demo worker.")
    contents = await image_service.read_case_image(image, settings=settings)
    pixels = await asyncio.to_thread(_decode_photo, contents)
    return await predict(module_code, image=pixels, metadata=metadata, settings=settings)
