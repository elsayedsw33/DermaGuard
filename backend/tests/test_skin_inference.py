"""Synthetic checks for two-stage skin inference and safe model failures."""

from pathlib import Path

import numpy as np
import pytest
from app.ml.base import ModelVersion
from app.ml.decision import InvalidProbabilitiesError, apply_decision_rules
from app.ml.modules.skin.predictor import (
    InferenceUnavailableError,
    SkinPredictor,
    _load_model,
)

_TYPE_CLASSES = ("akiec", "bcc", "bkl", "df", "mel", "nv", "scc", "vasc")


class _FakeImageOps:
    def resize(self, value: np.ndarray, size: tuple[int, int]) -> np.ndarray:
        assert size == (300, 300)
        return value


class _FakeTensorFlow:
    float32 = np.float32
    image = _FakeImageOps()

    @staticmethod
    def convert_to_tensor(value: np.ndarray, *, dtype: object) -> np.ndarray:
        return np.asarray(value, dtype=dtype)

    @staticmethod
    def expand_dims(value: np.ndarray, axis: int) -> np.ndarray:
        return np.expand_dims(value, axis=axis)


class _FakeModel:
    def __init__(self, values: list[float]) -> None:
        self.values = values
        self.calls = 0

    def __call__(self, inputs: object, *, training: bool = False) -> np.ndarray:
        assert training is False
        assert isinstance(inputs, np.ndarray)
        assert inputs.shape == (1, 300, 300, 3)
        self.calls += 1
        return np.asarray([self.values], dtype=np.float32)


def _predictor(binary: list[float], lesion: list[float]) -> tuple[SkinPredictor, _FakeModel]:
    predictor = object.__new__(SkinPredictor)
    binary_model = _FakeModel(binary)
    predictor._malignancy_model = binary_model
    predictor._lesion_model = _FakeModel(lesion)
    predictor._malignancy_classes = ("benign", "malignant")
    predictor._lesion_classes = _TYPE_CLASSES
    predictor._target_size = (300, 300)
    predictor._tf = _FakeTensorFlow()
    predictor._uncertainty_threshold = 0.60
    predictor._alert_threshold = 0.25
    predictor._alert_top_k = 2
    predictor._high_risk_classes = frozenset({"mel", "bcc", "scc"})
    predictor._malignancy_version = ModelVersion("binary-v1", "a" * 64)
    predictor._lesion_version = ModelVersion("type-v1", "b" * 64)
    return predictor, binary_model


def test_benign_prediction_skips_type_model_and_keeps_disclaimer() -> None:
    predictor, binary_model = _predictor([0.91, 0.09], [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0])

    result = predictor.predict(np.zeros((300, 300, 3), dtype=np.uint8), {})

    assert binary_model.calls == 1
    assert "lesion_type.akiec" not in result.probabilities
    assert result.probabilities["malignancy.benign"] == pytest.approx(0.91)
    assert result.needs_specialist is False
    assert result.high_risk_alert is False
    assert result.disclaimer == "AI suggestion — requires clinician confirmation."
    assert set(result.model_versions) == {"malignancy"}


def test_malignant_prediction_runs_type_model_and_sets_flags() -> None:
    lesion = [0.35, 0.05, 0.05, 0.05, 0.30, 0.05, 0.10, 0.05]
    predictor, _ = _predictor([0.10, 0.90], lesion)

    result = predictor.predict(np.zeros((300, 300, 3), dtype=np.uint8), {})

    assert result.probabilities["malignancy.malignant"] == pytest.approx(0.90)
    assert result.probabilities["lesion_type.mel"] == pytest.approx(0.30)
    assert result.needs_specialist is True
    assert result.high_risk_alert is True
    assert {"malignancy", "lesion_type"} == set(result.model_versions)
    assert len(result.top3) == 3


def test_invalid_model_shape_fails_without_returning_partial_prediction() -> None:
    predictor, _ = _predictor([0.7], [0.0] * 8)

    with pytest.raises(InferenceUnavailableError):
        predictor.predict(np.zeros((300, 300, 3), dtype=np.uint8), {})


def test_invalid_probability_distribution_is_rejected() -> None:
    with pytest.raises(InvalidProbabilitiesError):
        apply_decision_rules(
            {"benign": 0.7, "malignant": 0.4},
            uncertainty_threshold=0.6,
            high_risk_classes=frozenset(),
            alert_probability_threshold=0.25,
        )


def test_model_checksum_mismatch_fails_before_loading_runtime(tmp_path: Path) -> None:
    model_file = tmp_path / "model.keras"
    model_file.write_bytes(b"not-a-model")

    with pytest.raises(InferenceUnavailableError, match="integrity checks"):
        _load_model(
            models_dir=tmp_path,
            model_spec={
                "file": model_file.name,
                "sha256": "0" * 64,
                "version": "test-v1",
            },
        )
