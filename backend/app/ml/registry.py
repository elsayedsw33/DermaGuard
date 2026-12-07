"""Load predictors through their manifest-defined module entry point."""

import importlib
import re
from functools import lru_cache
from pathlib import Path
from typing import cast

import yaml  # type: ignore[import-untyped]

from app.ml.base import BasePredictor


class ModuleConfigurationError(RuntimeError):
    """Raised when a diagnostic module manifest or factory is invalid."""


def read_module_manifest(module_code: str) -> dict[str, object]:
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
    return cast(dict[str, object], data)


@lru_cache(maxsize=8)
def _load_predictor(module_code: str, models_dir: str) -> BasePredictor:
    manifest = read_module_manifest(module_code)
    factory_path = manifest.get("predictor")
    if not isinstance(factory_path, str) or ":" not in factory_path:
        raise ModuleConfigurationError("Diagnostic predictor is not configured.")
    module_path, factory_name = factory_path.split(":", maxsplit=1)
    if not module_path.startswith("app.ml.modules.") or not factory_name.isidentifier():
        raise ModuleConfigurationError("Diagnostic predictor is invalid.")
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


def get_predictor(module_code: str, *, models_dir: Path) -> BasePredictor:
    """Return one cached predictor instance per module and model directory per process."""

    return _load_predictor(module_code, str(models_dir.resolve()))


def clear_predictor_cache() -> None:
    """Clear process predictor instances, intended for controlled model activation."""

    _load_predictor.cache_clear()
