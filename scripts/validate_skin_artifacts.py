"""Run a technical load/output smoke check on the two local skin artifacts."""

from __future__ import annotations

import gc
import hashlib
from pathlib import Path

import numpy as np
import tensorflow as tf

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


def _synthetic_input() -> np.ndarray:
    coordinates = np.linspace(0.0, 255.0, 300, dtype=np.float32)
    red = np.broadcast_to(coordinates[None, :], (300, 300))
    green = np.broadcast_to(coordinates[:, None], (300, 300))
    blue = np.full((300, 300), 127.5, dtype=np.float32)
    return np.stack((red, green, blue), axis=-1)[None, ...]


def _check_artifact(
    stage: str, filename: str, output_width: int, expected_sha256: str
) -> None:
    path = _PROJECT_ROOT / filename
    if not path.is_file():
        raise FileNotFoundError(f"Expected local model artifact is missing: {filename}")
    actual_sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual_sha256 != expected_sha256:
        raise ValueError(
            f"SHA-256 mismatch for {filename}; update only after artifact review."
        )

    model = tf.keras.models.load_model(path, compile=False)
    if tuple(model.input_shape) != (None, 300, 300, 3):
        raise ValueError(f"Unexpected input shape for {filename}: {model.input_shape}")
    if tuple(model.output_shape) != (None, output_width):
        raise ValueError(
            f"Unexpected output shape for {filename}: {model.output_shape}"
        )

    probabilities = np.asarray(model(_synthetic_input(), training=False))
    if probabilities.shape != (1, output_width) or not np.isfinite(probabilities).all():
        raise ValueError(f"Invalid synthetic output for {filename}.")
    if (probabilities < 0).any() or (probabilities > 1).any():
        raise ValueError(f"Output values fall outside [0, 1] for {filename}.")
    np.testing.assert_allclose(
        probabilities.sum(axis=1), np.ones(1), rtol=1e-5, atol=1e-6
    )

    print(
        f"{stage}: PASS; sha256={actual_sha256}; input=(1, 300, 300, 3); output=(1, {output_width})"
    )
    del model, probabilities
    tf.keras.backend.clear_session()
    gc.collect()


def main() -> None:
    """Validate structure and numerical output without assigning diagnoses."""

    tf.config.threading.set_intra_op_parallelism_threads(2)
    tf.config.threading.set_inter_op_parallelism_threads(2)
    for artifact in _ARTIFACTS:
        _check_artifact(*artifact)
    print(
        "Synthetic tensor checks passed; output class mappings still require confirmation."
    )


if __name__ == "__main__":
    main()
