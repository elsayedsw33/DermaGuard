"""Synthetic checks for skin inference routing and safe model failures."""

import sys
from pathlib import Path

import numpy as np
import pytest
from app.ml.base import ModelVersion
from app.ml.decision import InvalidProbabilitiesError, apply_decision_rules
from app.ml.modules.skin import predictor as skin
from app.ml.modules.skin.predictor import (
    InferenceUnavailableError,
    SkinPredictor,
    _load_model,
)
from app.ml.registry import read_module_manifest


class _FakeImageOps:
    def resize(self, value: np.ndarray, size: tuple[int, int]) -> np.ndarray:
        return np.broadcast_to(value[0, 0], (*size, 3))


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
    def __init__(self, values: list[float], size: int = 300) -> None:
        self.values = values
        self.size = size
        self.calls = 0

    def __call__(self, inputs: object, *, training: bool = False) -> np.ndarray:
        assert training is False
        assert isinstance(inputs, np.ndarray)
        assert inputs.shape == (1, self.size, self.size, 3)
        self.calls += 1
        return np.asarray([self.values], dtype=np.float32)


def _predictor(
    monkeypatch: pytest.MonkeyPatch,
    models_dir: Path,
    disease: list[float],
    lesion: list[float],
    profile: str = "default",
) -> tuple[SkinPredictor, dict[str, _FakeModel]]:
    models = {
        "disease": _FakeModel(disease, size=512),
        "lesion_type": _FakeModel(lesion),
    }
    files = {"new_skin.2.keras": "disease", "best_model_final.keras": "lesion_type"}

    def load_model(*, models_dir: Path, model_spec: dict[str, str]):
        stage = files[model_spec["file"]]
        return models[stage], ModelVersion(model_spec["version"], model_spec["sha256"])

    monkeypatch.setattr(skin, "_load_model", load_model)
    monkeypatch.setitem(sys.modules, "tensorflow", _FakeTensorFlow())
    predictor = SkinPredictor(
        manifest=read_module_manifest("skin", profile=profile), models_dir=models_dir
    )
    return predictor, models


@pytest.mark.parametrize(
    ("disease", "stages", "needs_specialist"),
    [
        ([0.95, 0, 0, 0, 0.05, 0], ["disease"], False),
        ([0, 0.95, 0, 0, 0, 0.05], ["disease"], False),
        ([0, 0, 0.95, 0, 0, 0.05], ["disease"], False),
        ([0, 0, 0, 0.95, 0.05, 0], ["disease"], False),
        ([0.32, 0.10, 0.30, 0, 0, 0.28], ["disease"], True),
        ([0, 0, 0.02, 0, 0.96, 0.02], ["disease", "lesion_type"], False),
        ([0, 0, 0, 0, 0.03, 0.97], ["disease", "lesion_type"], False),
    ],
)
@pytest.mark.parametrize("profile", ["default", "disease_first"])
def test_skin_v2_routes_both_lesion_groups_directly_to_typing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    disease: list[float],
    stages: list[str],
    needs_specialist: bool,
    profile: str,
) -> None:
    lesion = [0.04, 0.05, 0.04, 0.04, 0.75, 0.02, 0.04, 0.02]
    predictor, models = _predictor(monkeypatch, tmp_path, disease, lesion, profile)
    result = predictor.predict(np.zeros((240, 280, 3), dtype=np.uint8), {})

    assert list(result.model_versions) == stages
    assert [stage for stage, model in models.items() if model.calls] == stages
    assert result.top3[0]["stage"] == stages[-1]
    assert result.probabilities["disease.benign"] == pytest.approx(disease[4])
    assert result.probabilities["disease.malignant"] == pytest.approx(disease[5])
    assert not any(key.startswith("malignancy.") for key in result.probabilities)
    assert result.needs_specialist is needs_specialist
    assert result.high_risk_alert is ("lesion_type" in stages)
    assert result.disclaimer == "AI suggestion — requires clinician confirmation."


def test_invalid_type_output_fails_without_returning_partial_prediction(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    predictor, _ = _predictor(monkeypatch, tmp_path, [0, 0, 0, 0, 0.1, 0.9], [0.7])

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
