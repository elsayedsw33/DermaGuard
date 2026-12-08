"""Resolve local model weights only after checking their immutable identity."""

from collections.abc import Mapping
from hashlib import file_digest
from pathlib import Path

from app.ml.base import ModelVersion


class InferenceUnavailableError(RuntimeError):
    """Raised when pinned model artifacts are missing, changed, or unusable."""


def verified_artifact(
    models_dir: Path, model_spec: Mapping[str, object]
) -> tuple[Path, ModelVersion]:
    filename = model_spec.get("file")
    expected_sha256 = model_spec.get("sha256")
    version = model_spec.get("version")
    if (
        not isinstance(filename, str)
        or not filename
        or not isinstance(expected_sha256, str)
        or not isinstance(version, str)
        or not version
    ):
        raise InferenceUnavailableError("Model configuration is invalid.")
    model_path = (models_dir / filename).resolve()
    if model_path.parent != models_dir.resolve() or not model_path.is_file():
        raise InferenceUnavailableError("A configured model artifact is unavailable.")
    with model_path.open("rb") as source:
        actual_sha256 = file_digest(source, "sha256").hexdigest()
    if actual_sha256 != expected_sha256:
        raise InferenceUnavailableError("A configured model artifact failed integrity checks.")
    return model_path, ModelVersion(version=version, sha256=actual_sha256)
