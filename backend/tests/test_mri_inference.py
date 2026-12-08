"""MRI preprocessing, output contract, and optional supplied-artifact check."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest
from app.ml.artifacts import InferenceUnavailableError
from app.ml.modules.brain_mri import predictor
from app.ml.modules.brain_mri.preprocess import prepare_slice
from app.ml.registry import get_predictor, read_module_manifest

_PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_mri_preprocessing_matches_nearest_neighbor_rgb_and_unit_scaling() -> None:
    source = np.array([[[0, 255, 0], [255, 0, 0]], [[0, 0, 255], [255, 255, 255]]], dtype=np.uint8)
    expected = np.repeat(np.repeat(source, 2, axis=0), 3, axis=1)[None, ...] / 255
    tensor = prepare_slice(source, dimensions=(4, 6))
    assert tensor.dtype == np.float32
    np.testing.assert_array_equal(tensor, expected)
    with pytest.raises(ValueError, match="decoded RGB"):
        prepare_slice(source[:, :, 0], dimensions=(299, 299))


def test_mri_refuses_a_changed_archive_before_loading(tmp_path: Path) -> None:
    (tmp_path / "mri.keras").write_bytes(b"wrong model")
    with pytest.raises(InferenceUnavailableError, match="integrity checks"):
        predictor.BrainMriPredictor(manifest=read_module_manifest("brain_mri"), models_dir=tmp_path)


@pytest.mark.skipif(
    not (_PROJECT_ROOT / "mri.keras").is_file() or importlib.util.find_spec("tensorflow") is None,
    reason="The local MRI artifact and optional TensorFlow runtime are required.",
)
def test_supplied_mri_artifact_runs_with_the_skin_disease_first_profile() -> None:
    model = get_predictor("brain_mri", models_dir=_PROJECT_ROOT, profile="disease_first")
    result = model.predict(np.zeros((299, 299, 3), dtype=np.uint8), {})
    assert list(result.probabilities) == [
        "mri_slice.glioma",
        "mri_slice.meningioma",
        "mri_slice.notumor",
        "mri_slice.pituitary",
    ]
    np.testing.assert_allclose(
        list(result.probabilities.values()),
        [0.0533808, 0.08513904, 0.8462622, 0.01521802],
        atol=0.002,
    )
    assert result.model_versions["mri_slice"].version == "brain-mri-f661fcec05bc"
    assert result.top3[0]["class"] == "notumor"
    assert not result.high_risk_alert
