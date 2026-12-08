"""Load predictors through their manifest-defined module entry point."""

import importlib
import os
import re
import sys
from functools import lru_cache
from pathlib import Path
from typing import cast

import yaml  # type: ignore[import-untyped]

from app.ml.base import BasePredictor


class ModuleConfigurationError(RuntimeError):
    """Raised when a diagnostic module manifest or factory is invalid."""


def read_module_manifest(module_code: str, *, profile: str = "default") -> dict[str, object]:
    if re.fullmatch(r"[a-z][a-z0-9_]{0,79}", module_code) is None:
        raise ModuleConfigurationError("Diagnostic module configuration is invalid.")
    manifest_path = Path(__file__).parent / "modules" / module_code / "manifest.yaml"
    try:
        with manifest_path.open("r", encoding="utf-8") as manifest_file:
            data = yaml.safe_load(manifest_file)
    except (OSError, yaml.YAMLError) as exc:
        raise ModuleConfigurationError("Diagnostic module configuration is unavailable.") from exc
    if not isinstance(data, dict) or data.get("code") != module_code:
        raise ModuleConfigurationError("Diagnostic module configuration is invalid.")
    manifest = cast(dict[str, object], data)
    profiles = manifest.get("prediction_profiles")
    if profiles is None:
        return manifest

    stages = profiles.get(profile) if isinstance(profiles, dict) else None
    models = manifest.get("models")
    if (
        not isinstance(models, dict)
        or not isinstance(stages, list)
        or not stages
        or not all(isinstance(stage, str) and stage in models for stage in stages)
        or len(set(stages)) != len(stages)
    ):
        raise ModuleConfigurationError("Diagnostic prediction profile is invalid.")
    return {**manifest, "models": {stage: models[stage] for stage in stages}}


@lru_cache(maxsize=8)
def _load_predictor(module_code: str, models_dir: str, profile: str) -> BasePredictor:
    manifest = read_module_manifest(module_code, profile=profile)
    factory_path = manifest.get("predictor")
    if not isinstance(factory_path, str) or ":" not in factory_path:
        raise ModuleConfigurationError("Diagnostic predictor is not configured.")
    module_path, factory_name = factory_path.split(":", maxsplit=1)
    if not module_path.startswith("app.ml.modules.") or not factory_name.isidentifier():
        raise ModuleConfigurationError("Diagnostic predictor is invalid.")
    if sys.platform == "win32":
        # Avoid the oneDNN CPU stalls observed with the local Windows TensorFlow build.
        os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")
        os.environ.setdefault("OMP_NUM_THREADS", "1")
        os.environ.setdefault("TF_NUM_INTRAOP_THREADS", "1")
        os.environ.setdefault("TF_NUM_INTEROP_THREADS", "1")
    try:
        module = importlib.import_module(module_path)
        factory = getattr(module, factory_name)
        predictor = factory(manifest=manifest, models_dir=Path(models_dir))
    except Exception as exc:
        raise ModuleConfigurationError("Diagnostic predictor could not be initialized.") from exc
    if not isinstance(predictor, BasePredictor):
        raise ModuleConfigurationError(
            "Diagnostic predictor does not implement the module contract."
        )
    return predictor


def get_predictor(module_code: str, *, models_dir: Path, profile: str = "default") -> BasePredictor:
    """Return a cached predictor for the selected module, directory, and profile."""

    return _load_predictor(module_code, str(models_dir.resolve()), profile)


def clear_predictor_cache() -> None:
    """Clear process predictor instances, intended for controlled model activation."""

    _load_predictor.cache_clear()
