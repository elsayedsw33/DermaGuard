"""Two-stage skin inference using manifest-pinned Keras artifacts."""

from __future__ import annotations

import hashlib
import importlib
import math
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Protocol, cast

import numpy as np

from app.ml.base import BasePredictor, ModelVersion, PredictionResult
from app.ml.decision import apply_decision_rules
from app.ml.modules.skin.preprocess import prepare_rgb_image


class InferenceUnavailableError(RuntimeError):
    """Raised when pinned model artifacts are missing, changed, or unusable."""


class _KerasModel(Protocol):
    def __call__(self, inputs: object, *, training: bool = False) -> object: ...


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as model_file:
        for chunk in iter(lambda: model_file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_model(
    *,
    models_dir: Path,
    model_spec: Mapping[str, object],
) -> tuple[_KerasModel, ModelVersion]:
    filename = model_spec.get("file")
    expected_sha256 = model_spec.get("sha256")
    version = model_spec.get("version")
    if not all(isinstance(value, str) and value for value in (filename, expected_sha256, version)):
        raise InferenceUnavailableError("Skin model configuration is invalid.")

    model_path = (models_dir / cast(str, filename)).resolve()
    root = models_dir.resolve()
    if model_path.parent != root or not model_path.is_file():
        raise InferenceUnavailableError("A configured skin model artifact is unavailable.")
    actual_sha256 = _sha256(model_path)
    if actual_sha256 != expected_sha256:
        raise InferenceUnavailableError("A configured skin model artifact failed integrity checks.")

    try:
        keras_models = importlib.import_module("tensorflow.keras.models")
        loaded = keras_models.load_model(str(model_path), compile=False)
    except Exception as exc:
        raise InferenceUnavailableError("A configured skin model could not be loaded.") from exc
    return cast(_KerasModel, loaded), ModelVersion(version=cast(str, version), sha256=actual_sha256)


class SkinPredictor(BasePredictor):
    """Run the malignancy classifier and conditionally the lesion-type classifier."""

    def __init__(self, *, manifest: Mapping[str, object], models_dir: Path) -> None:
        self._manifest = manifest
        models = manifest.get("models")
        if not isinstance(models, Mapping):
            raise InferenceUnavailableError("Skin model configuration is invalid.")
        malignancy_spec = models.get("malignancy")
        lesion_spec = models.get("lesion_type")
        if not isinstance(malignancy_spec, Mapping) or not isinstance(lesion_spec, Mapping):
            raise InferenceUnavailableError("Skin model configuration is invalid.")

        self._malignancy_classes = self._class_names(malignancy_spec)
        self._lesion_classes = self._class_names(lesion_spec)
        input_config = manifest.get("input")
        if not isinstance(input_config, Mapping):
            raise InferenceUnavailableError("Skin input configuration is invalid.")
        dimensions = input_config.get("model_dimensions")
        if (
            not isinstance(dimensions, list)
            or len(dimensions) != 2
            or not all(
                isinstance(value, int) and not isinstance(value, bool) for value in dimensions
            )
            or any(value < 1 for value in dimensions)
            or input_config.get("color_order") != "RGB"
            or input_config.get("scaling") != "float32_0_255"
        ):
            raise InferenceUnavailableError("Skin input configuration is invalid.")
        self._target_size = (dimensions[0], dimensions[1])
        expected_lesions = ("akiec", "bcc", "bkl", "df", "mel", "nv", "scc", "vasc")
        if (
            self._malignancy_classes != ("benign", "malignant")
            or self._lesion_classes != expected_lesions
        ):
            raise InferenceUnavailableError("Skin class order does not match the validated models.")

        self._malignancy_model, self._malignancy_version = _load_model(
            models_dir=models_dir, model_spec=malignancy_spec
        )
        self._lesion_model, self._lesion_version = _load_model(
            models_dir=models_dir, model_spec=lesion_spec
        )
        self._uncertainty_threshold = self._number(manifest, "uncertainty_threshold")
        self._alert_threshold = self._number(manifest, "alert_probability_threshold")
        raw_high_risk = manifest.get("high_risk_classes")
        self._high_risk_classes = (
            frozenset(item for item in raw_high_risk if isinstance(item, str))
            if isinstance(raw_high_risk, list)
            else frozenset()
        )
        if not self._high_risk_classes.issubset(self._lesion_classes):
            raise InferenceUnavailableError("Skin high-risk class configuration is invalid.")
        alert_top_k = manifest.get("alert_top_k", 2)
        if isinstance(alert_top_k, bool) or not isinstance(alert_top_k, int) or alert_top_k < 1:
            raise InferenceUnavailableError("Skin decision configuration is invalid.")
        self._alert_top_k = alert_top_k

        try:
            self._tf = importlib.import_module("tensorflow")
        except ImportError as exc:
            raise InferenceUnavailableError(
                "The optional TensorFlow runtime is not installed."
            ) from exc

    @staticmethod
    def _class_names(model_spec: Mapping[str, object]) -> tuple[str, ...]:
        classes = model_spec.get("classes")
        if not isinstance(classes, list) or not all(isinstance(item, str) for item in classes):
            raise InferenceUnavailableError("Skin class configuration is invalid.")
        return tuple(classes)

    @staticmethod
    def _number(values: Mapping[str, object], key: str) -> float:
        value = values.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise InferenceUnavailableError("Skin decision configuration is invalid.")
        number = float(value)
        if not math.isfinite(number) or not 0 <= number <= 1:
            raise InferenceUnavailableError("Skin decision configuration is invalid.")
        return number

    @staticmethod
    def _stage_probabilities(
        model: _KerasModel,
        tensor: object,
        classes: tuple[str, ...],
    ) -> dict[str, float]:
        output = np.asarray(model(tensor, training=False), dtype=np.float64)
        if output.shape != (1, len(classes)):
            raise InferenceUnavailableError("A skin model returned an unexpected output shape.")
        probabilities = {label: float(output[0, index]) for index, label in enumerate(classes)}
        # Shared decision logic validates finiteness, bounds, and the row sum.
        apply_decision_rules(
            probabilities,
            uncertainty_threshold=1.0,
            high_risk_classes=frozenset(),
            alert_probability_threshold=1.0,
        )
        return probabilities

    def predict(self, image: object, metadata: Mapping[str, object]) -> PredictionResult:
        """Return staged probabilities for one decoded RGB image."""

        del metadata  # The supplied model artifacts were trained on images only.
        if not isinstance(image, np.ndarray):
            raise ValueError("Skin inference requires a decoded RGB image array.")
        started = time.perf_counter()
        image_bytes = np.ascontiguousarray(image).tobytes()
        image_sha256 = hashlib.sha256(image_bytes).hexdigest()
        tensor = prepare_rgb_image(image, target_size=self._target_size, tf=self._tf)

        malignancy = self._stage_probabilities(
            self._malignancy_model, tensor, self._malignancy_classes
        )
        malignancy_decision = apply_decision_rules(
            malignancy,
            uncertainty_threshold=self._uncertainty_threshold,
            high_risk_classes=frozenset(),
            alert_probability_threshold=self._alert_threshold,
        )
        stage_probabilities: dict[str, dict[str, float]] = {"malignancy": malignancy}
        final_stage = "malignancy"
        needs_specialist = malignancy_decision.needs_specialist
        high_risk_alert = False

        if max(malignancy, key=malignancy.__getitem__) == "malignant":
            lesion_type = self._stage_probabilities(
                self._lesion_model, tensor, self._lesion_classes
            )
            lesion_decision = apply_decision_rules(
                lesion_type,
                uncertainty_threshold=self._uncertainty_threshold,
                high_risk_classes=self._high_risk_classes,
                alert_probability_threshold=self._alert_threshold,
                alert_top_k=self._alert_top_k,
            )
            stage_probabilities["lesion_type"] = lesion_type
            final_stage = "lesion_type"
            needs_specialist = needs_specialist or lesion_decision.needs_specialist
            high_risk_alert = lesion_decision.high_risk_alert

        probabilities = {
            f"{stage}.{label}": probability
            for stage, stage_values in stage_probabilities.items()
            for label, probability in stage_values.items()
        }
        final_probabilities = stage_probabilities[final_stage]
        final_top3 = sorted(final_probabilities.items(), key=lambda item: item[1], reverse=True)[:3]
        model_versions = {"malignancy": self._malignancy_version}
        if "lesion_type" in stage_probabilities:
            model_versions["lesion_type"] = self._lesion_version

        return PredictionResult(
            probabilities=probabilities,
            top3=[
                {"stage": final_stage, "class": label, "probability": probability}
                for label, probability in final_top3
            ],
            needs_specialist=needs_specialist,
            high_risk_alert=high_risk_alert,
            model_versions=model_versions,
            input_sha256=image_sha256,
            inference_ms=max(0, round((time.perf_counter() - started) * 1000)),
        )
