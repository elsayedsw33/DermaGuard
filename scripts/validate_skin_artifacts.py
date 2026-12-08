"""Run a technical load/output smoke check on local Skin artifacts."""

from __future__ import annotations

import argparse
import gc
import hashlib
import os
import sys
from pathlib import Path
from types import ModuleType

import numpy as np

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_ARTIFACTS = (
    (
        "binary",
        "benign_&_malignant_model.keras",
        2,
        "58eaa30eea97d4b25014a304a288ab32dcaeb153458507114217e01b8e2d20fd",
    ),
    (
        "type",
        "best_model_final.keras",
        8,
        "a71aedac0c1b729aaaaaf2c68b916171f4fffee3a4f37581b2b590194aaf2d6f",
    ),
)
_DISEASE_ARTIFACT = (
    "disease",
    "new_skin.2.keras",
    6,
    "1cd3d1a741cbd01cae10ef6871c7413e78fe518125c4160d69e6f8378df2d8d8",
)


def _synthetic_input(size: int) -> np.ndarray:
    coordinates = np.linspace(0.0, 255.0, size, dtype=np.float32)
    red = np.broadcast_to(coordinates[None, :], (size, size))
    green = np.broadcast_to(coordinates[:, None], (size, size))
    blue = np.full((size, size), 127.5, dtype=np.float32)
    return np.stack((red, green, blue), axis=-1)[None, ...]


def _check_artifact(
    stage: str,
    filename: str,
    output_width: int,
    expected_sha256: str,
    *,
    tf: ModuleType,
    size: int = 300,
) -> None:
    path = _PROJECT_ROOT / filename
    if not path.is_file():
        raise FileNotFoundError(f"Expected local model artifact is missing: {filename}")
    with path.open("rb") as artifact:
        actual_sha256 = hashlib.file_digest(artifact, "sha256").hexdigest()
    if actual_sha256 != expected_sha256:
        raise ValueError(f"SHA-256 mismatch for {filename}; update only after artifact review.")

    model = tf.keras.models.load_model(path, compile=False, safe_mode=True)
    if tuple(model.input_shape) != (None, size, size, 3):
        raise ValueError(f"Unexpected input shape for {filename}: {model.input_shape}")
    if tuple(model.output_shape) != (None, output_width):
        raise ValueError(f"Unexpected output shape for {filename}: {model.output_shape}")

    probabilities = np.asarray(model(_synthetic_input(size), training=False))
    if probabilities.shape != (1, output_width) or not np.isfinite(probabilities).all():
        raise ValueError(f"Invalid synthetic output for {filename}.")
    if (probabilities < 0).any() or (probabilities > 1).any():
        raise ValueError(f"Output values fall outside [0, 1] for {filename}.")
    np.testing.assert_allclose(probabilities.sum(axis=1), np.ones(1), rtol=1e-5, atol=1e-6)

    print(
        f"{stage}: PASS; sha256={actual_sha256}; "
        f"input=(1, {size}, {size}, 3); output=(1, {output_width})"
    )
    del model, probabilities
    tf.keras.backend.clear_session()
    gc.collect()


def main() -> None:
    """Validate structure and numerical output without assigning diagnoses."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disease-only", action="store_true", help="Check new_skin.2.keras only.")
    args = parser.parse_args()
    if sys.platform == "win32":
        os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")
        os.environ.setdefault("OMP_NUM_THREADS", "1")
    threads = "1" if sys.platform == "win32" else "2"
    os.environ.setdefault("TF_NUM_INTRAOP_THREADS", threads)
    os.environ.setdefault("TF_NUM_INTEROP_THREADS", threads)
    import tensorflow as tf

    if args.disease_only:
        _check_artifact(*_DISEASE_ARTIFACT, size=512, tf=tf)
    else:
        for artifact in _ARTIFACTS:
            _check_artifact(*artifact, tf=tf)
        if (_PROJECT_ROOT / _DISEASE_ARTIFACT[1]).is_file():
            _check_artifact(*_DISEASE_ARTIFACT, size=512, tf=tf)
    print("Synthetic tensor checks passed; output class mappings still require confirmation.")


if __name__ == "__main__":
    main()
