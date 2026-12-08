"""Skin inference using manifest-pinned Keras artifacts."""

from __future__ import annotations

import hashlib
import importlib
import math
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, cast

import numpy as np

from app.ml.artifacts import InferenceUnavailableError, verified_artifact
from app.ml.base import BasePredictor, ModelVersion, PredictionResult
from app.ml.decision import DecisionFlags, apply_decision_rules
from app.ml.modules.skin.preprocess import prepare_rgb_image


class _KerasModel(Protocol):
    def __call__(self, inputs: object, *, training: bool = False) -> object: ...


@dataclass(frozen=True, slots=True)
class _DiseaseStage:
    model: _KerasModel
    version: ModelVersion
    classes: tuple[str, ...]
    target_size: tuple[int, int]
    next_stage_class: str


def _load_model(
    *,
    models_dir: Path,
    model_spec: Mapping[str, object],
) -> tuple[_KerasModel, ModelVersion]:
    model_path, version = verified_artifact(models_dir, model_spec)
    try:
        keras_models = importlib.import_module("tensorflow.keras.models")
        loaded = keras_models.load_model(str(model_path), compile=False, safe_mode=True)
    except Exception as exc:
        raise InferenceUnavailableError("A configured skin model could not be loaded.") from exc
    return cast(_KerasModel, loaded), version


class SkinPredictor(BasePredictor):
    """Run the optional disease group stage before the existing lesion cascade."""

    def __init__(self, *, manifest: Mapping[str, object], models_dir: Path) -> None:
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
        if (
            not isinstance(input_config, Mapping)
            or input_config.get("color_order") != "RGB"
            or input_config.get("scaling") != "float32_0_255"
        ):
            raise InferenceUnavailableError("Skin input configuration is invalid.")
        self._target_size = self._dimensions(input_config.get("model_dimensions"))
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
        self._disease: _DiseaseStage | None = None
        if "disease" in models:
            disease_spec = models["disease"]
            if not isinstance(disease_spec, Mapping):
                raise InferenceUnavailableError("Skin disease model configuration is invalid.")
            classes = self._class_names(disease_spec)
            next_stage_class = disease_spec.get("next_stage_class")
            if not isinstance(next_stage_class, str) or next_stage_class not in classes:
                raise InferenceUnavailableError("Skin disease routing configuration is invalid.")
            target_size = self._dimensions(disease_spec.get("input_dimensions"))
            model, version = _load_model(models_dir=models_dir, model_spec=disease_spec)
            self._disease = _DiseaseStage(model, version, classes, target_size, next_stage_class)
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
    def _dimensions(dimensions: object) -> tuple[int, int]:
        if (
            not isinstance(dimensions, list)
            or len(dimensions) != 2
            or not all(type(value) is int and value > 0 for value in dimensions)
        ):
            raise InferenceUnavailableError("Skin model input dimensions are invalid.")
        return dimensions[0], dimensions[1]

    @staticmethod
    def _class_names(model_spec: Mapping[str, object]) -> tuple[str, ...]:
        classes = model_spec.get("classes")
        if (
            not isinstance(classes, list)
            or not classes
            or not all(isinstance(item, str) and item for item in classes)
            or len(set(classes)) != len(classes)
        ):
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

    def _decision(
        self, probabilities: Mapping[str, float], *, lesion_type: bool = False
    ) -> DecisionFlags:
        return apply_decision_rules(
            probabilities,
            uncertainty_threshold=self._uncertainty_threshold,
            high_risk_classes=self._high_risk_classes if lesion_type else frozenset(),
            alert_probability_threshold=self._alert_threshold,
            alert_top_k=self._alert_top_k,
        )

    def predict(self, image: object, metadata: Mapping[str, object]) -> PredictionResult:
        """Return staged probabilities for one decoded RGB image."""

        del metadata  # The supplied model artifacts were trained on images only.
        if not isinstance(image, np.ndarray):
            raise ValueError("Skin inference requires a decoded RGB image array.")
        started = time.perf_counter()
        image_bytes = np.ascontiguousarray(image).tobytes()
        image_sha256 = hashlib.sha256(image_bytes).hexdigest()
        stage_probabilities: dict[str, dict[str, float]] = {}
        model_versions: dict[str, ModelVersion] = {}
        needs_specialist = False
        high_risk_alert = False
        run_malignancy = True

        if self._disease is not None:
            disease = self._disease
            disease_tensor = prepare_rgb_image(image, target_size=disease.target_size, tf=self._tf)
            groups = self._stage_probabilities(disease.model, disease_tensor, disease.classes)
            stage_probabilities["disease"] = groups
            model_versions["disease"] = disease.version
            needs_specialist = self._decision(groups).needs_specialist
            run_malignancy = max(groups, key=groups.__getitem__) == disease.next_stage_class

        if run_malignancy:
            tensor = prepare_rgb_image(image, target_size=self._target_size, tf=self._tf)
            malignancy = self._stage_probabilities(
                self._malignancy_model, tensor, self._malignancy_classes
            )
            stage_probabilities["malignancy"] = malignancy
            model_versions["malignancy"] = self._malignancy_version
            needs_specialist = needs_specialist or self._decision(malignancy).needs_specialist

            if max(malignancy, key=malignancy.__getitem__) == "malignant":
                lesion_type = self._stage_probabilities(
                    self._lesion_model, tensor, self._lesion_classes
                )
                lesion_decision = self._decision(lesion_type, lesion_type=True)
                stage_probabilities["lesion_type"] = lesion_type
                model_versions["lesion_type"] = self._lesion_version
                needs_specialist = needs_specialist or lesion_decision.needs_specialist
                high_risk_alert = lesion_decision.high_risk_alert
            elif self._disease is not None:
                needs_specialist = True

        probabilities = {
            f"{stage}.{label}": probability
            for stage, stage_values in stage_probabilities.items()
            for label, probability in stage_values.items()
        }
        final_stage = next(reversed(stage_probabilities))
        final_probabilities = stage_probabilities[final_stage]
        final_top3 = sorted(final_probabilities.items(), key=lambda item: item[1], reverse=True)[:3]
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
