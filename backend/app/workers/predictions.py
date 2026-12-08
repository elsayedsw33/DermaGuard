"""Run the local synthetic clinic's prediction queue in a separate process."""

import argparse
import asyncio
import logging

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import get_engine, get_session_factory
from app.ml.registry import ModuleConfigurationError, get_predictor
from app.repositories.auth import get_organization_by_slug
from app.services.predictions import run_next_prediction


async def run(*, once: bool, module_code: str | None = None, require_models: bool = False) -> None:
    settings = get_settings()
    if settings.app_env not in {"development", "test"}:
        raise RuntimeError("The synthetic demo worker requires a development or test environment.")
    configure_logging(settings.log_level)
    if not settings.demo_models_enabled:
        logging.getLogger("dermaguard.predictions").info("demo_models_disabled")
        return
    factory = get_session_factory()
    async with factory() as session:
        organization = await get_organization_by_slug(session, settings.demo_org_slug)
        if organization is None:
            raise RuntimeError("Seed the demo clinic before starting the worker.")
        org_id = organization.id

    if module_code is not None and module_code not in settings.demo_image_modules:
        raise ValueError("The requested demo module is disabled.")
    logger = logging.getLogger("dermaguard.predictions")
    for code in (module_code,) if module_code else settings.demo_image_modules:
        try:
            await asyncio.to_thread(
                get_predictor,
                code,
                models_dir=settings.models_dir,
                profile=settings.demo_prediction_profile,
            )
        except ModuleConfigurationError as exc:
            if require_models:
                raise RuntimeError(f"The {code} demo model could not be initialized.") from exc
            logger.warning("demo_predictor_preload_failed", extra={"module_code": code})
    logger.info("demo_prediction_worker_ready")
    while True:
        async with factory() as session:
            ran = await run_next_prediction(
                session, org_id=org_id, settings=settings, module_code=module_code
            )
        if once:
            return
        if not ran:
            await asyncio.sleep(2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--once", action="store_true", help="Process at most one queued prediction."
    )
    parser.add_argument("--module", help="Poll only the selected demo module.")
    parser.add_argument(
        "--require-models", action="store_true", help="Exit if an enabled model fails to load."
    )
    args = parser.parse_args()

    async def run_worker() -> None:
        try:
            await run(once=args.once, module_code=args.module, require_models=args.require_models)
        finally:
            await get_engine().dispose()

    try:
        asyncio.run(run_worker())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
