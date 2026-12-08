"""Optional runtime check for local, ignored skin model artifacts."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_MODEL_PATHS = (
    _PROJECT_ROOT / "benign_&_malignant_model.keras",
    _PROJECT_ROOT / "best_model_final.keras",
)


@pytest.mark.skipif(
    importlib.util.find_spec("tensorflow") is None
    or not all(path.is_file() for path in _MODEL_PATHS),
    reason="Install requirements-ml.txt and place both local .keras artifacts at the project root.",
)
def test_local_skin_artifacts_pass_synthetic_tensor_contract() -> None:
    result = subprocess.run(
        [sys.executable, str(_PROJECT_ROOT / "scripts" / "validate_skin_artifacts.py")],
        cwd=_PROJECT_ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert "binary: PASS" in result.stdout
    assert "type: PASS" in result.stdout
    if (_PROJECT_ROOT / "new_skin.2.keras").is_file():
        assert "disease: PASS" in result.stdout
