"""Common predictor interface and result values for diagnostic modules."""

import asyncio
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ModelVersion:
    """Identity of one immutable model artifact used for an inference."""

    version: str
    sha256: str


@dataclass(frozen=True, slots=True)
class PredictionResult:
    """Model output with per-stage probabilities and reproducibility data."""

    probabilities: dict[str, float]
    top3: list[dict[str, object]]
    needs_specialist: bool
    high_risk_alert: bool
    model_versions: dict[str, ModelVersion]
    input_sha256: str
    inference_ms: int
    disclaimer: str = "AI suggestion — requires clinician confirmation."


class BasePredictor(ABC):
    """Synchronous predictor contract with a safe async thread-pool adapter."""

    @abstractmethod
    def predict(self, image: object, metadata: Mapping[str, object]) -> PredictionResult:
        """Run inference on an already validated, decoded image."""

    async def predict_async(
        self, image: object, metadata: Mapping[str, object]
    ) -> PredictionResult:
        """Run CPU/GPU-bound inference outside the application's event loop."""

        return await asyncio.to_thread(self.predict, image, metadata)
