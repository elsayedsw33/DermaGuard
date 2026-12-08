"""Run the hash-pinned Keras 2 MRI export with the current TensorFlow runtime."""

import hashlib
import importlib
import time
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Protocol, cast
from zipfile import ZipFile

import numpy as np
from pydantic import BaseModel, Field

from app.ml.artifacts import InferenceUnavailableError, verified_artifact
from app.ml.base import BasePredictor, PredictionResult
from app.ml.decision import apply_decision_rules
from app.ml.modules.brain_mri.preprocess import prepare_slice

_STAGE = "mri_slice"
_LEGACY_LAYERS = "_layer_checkpoint_dependencies"


class _InputSpec(BaseModel):
    model_dimensions: tuple[int, int]


class _ModelSpec(BaseModel):
    file: str
    sha256: str
    version: str
    classes: tuple[str, ...]


class _Manifest(BaseModel):
    input: _InputSpec
    models: dict[str, _ModelSpec]
    uncertainty_threshold: float = Field(gt=0, le=1)
    high_risk_classes: frozenset[str]
    alert_probability_threshold: float = Field(ge=0, le=1)


class _KerasModel(Protocol):
    def __call__(self, inputs: object, *, training: bool = False) -> object: ...


class _WeightedLayer(Protocol):
    def set_weights(self, weights: list[object]) -> None: ...


class _WeightGroup(Protocol):
    def __getitem__(self, key: str) -> "_WeightGroup": ...
    def __iter__(self) -> Iterator[str]: ...
    def __len__(self) -> int: ...


class _WeightTensor(Protocol):
    def __getitem__(self, key: tuple[()]) -> object: ...


def _restore_layer(layer: _WeightedLayer, group: _WeightGroup) -> None:
    variables = group["vars"]
    layer.set_weights(
        [cast(_WeightTensor, variables[str(index)])[()] for index in range(len(variables))]
    )


def _legacy_layer_names(groups: _WeightGroup, prefix: str) -> list[str]:
    return sorted(
        (key for key in groups if key == prefix or key.startswith(f"{prefix}_")),
        key=lambda key: int(key.removeprefix(prefix).lstrip("_") or "0"),
    )


def _load_legacy_model(path: Path, dimensions: tuple[int, int], class_count: int) -> _KerasModel:
    """Recreate the notebook graph and read only its weights, bypassing legacy config loading."""
    keras = importlib.import_module("tensorflow.keras")
    h5py = importlib.import_module("h5py")
    input_shape = (*dimensions, 3)
    backbone = keras.applications.Xception(
        include_top=False, weights=None, input_shape=input_shape, pooling="max"
    )
    hidden = keras.layers.Dense(128, activation="relu")
    output = keras.layers.Dense(class_count, activation="softmax")
    model = keras.Sequential(
        [
            keras.Input(input_shape),
            backbone,
            keras.layers.Flatten(),
            keras.layers.Dropout(0.3),
            hidden,
            keras.layers.Dropout(0.25),
            output,
        ]
    )
    with (
        ZipFile(path) as archive,
        archive.open("model.weights.h5") as weights,
        h5py.File(weights, "r") as checkpoint,
    ):
        root = cast(_WeightGroup, checkpoint[_LEGACY_LAYERS])
        backbone_weights = root["functional"][_LEGACY_LAYERS]
        for layer_type, weight_prefix in (
            ("Conv2D", "conv2d"),
            ("SeparableConv2D", "separable_conv2d"),
            ("BatchNormalization", "batch_normalization"),
        ):
            layers = [layer for layer in backbone.layers if type(layer).__name__ == layer_type]
            names = _legacy_layer_names(backbone_weights, weight_prefix)
            for layer, name in zip(layers, names, strict=True):
                _restore_layer(layer, backbone_weights[name])
        _restore_layer(hidden, root["dense"])
        _restore_layer(output, root["dense_2"])
    return cast(_KerasModel, model)


class BrainMriPredictor(BasePredictor):
    """Classify one RGB export of a 2D brain MRI slice."""

    def __init__(self, *, manifest: Mapping[str, object], models_dir: Path) -> None:
        config = _Manifest.model_validate(manifest)
        spec = config.models[_STAGE]
        self._dimensions = config.input.model_dimensions
        self._classes = spec.classes
        self._config = config
        path, self._version = verified_artifact(models_dir, spec.model_dump())
        self._model = _load_legacy_model(path, self._dimensions, len(self._classes))

    def predict(self, image: object, metadata: Mapping[str, object]) -> PredictionResult:
        started = time.perf_counter()
        tensor = prepare_slice(image, dimensions=self._dimensions)
        scores = np.asarray(self._model(tensor, training=False), dtype=np.float64)
        if scores.shape != (1, len(self._classes)):
            raise InferenceUnavailableError("The MRI model returned an unexpected output shape.")
        probabilities = dict(zip(self._classes, map(float, scores[0]), strict=True))
        flags = apply_decision_rules(
            probabilities,
            uncertainty_threshold=self._config.uncertainty_threshold,
            high_risk_classes=self._config.high_risk_classes,
            alert_probability_threshold=self._config.alert_probability_threshold,
        )
        ranked = sorted(probabilities.items(), key=lambda item: item[1], reverse=True)[:3]
        return PredictionResult(
            probabilities={f"{_STAGE}.{label}": score for label, score in probabilities.items()},
            top3=[
                {"stage": _STAGE, "class": label, "probability": score} for label, score in ranked
            ],
            needs_specialist=flags.needs_specialist,
            high_risk_alert=flags.high_risk_alert,
            model_versions={_STAGE: self._version},
            input_sha256=hashlib.sha256(np.asarray(image).tobytes()).hexdigest(),
            inference_ms=max(0, round((time.perf_counter() - started) * 1000)),
        )
