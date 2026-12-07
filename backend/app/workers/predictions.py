"""Run the local synthetic clinic's prediction queue in a separate process."""

import argparse
import asyncio
import logging

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import get_engine, get_session_factory
from app.ml.registry import get_predictor
from app.repositories.auth import get_organization_by_slug
from app.services.predictions import run_next_prediction


async def run(*, once: bool) -> None:
    settings = get_settings()
    if settings.app_env not in {"development", "test"}:
        raise RuntimeError("The synthetic demo worker requires a development or test environment.")
    configure_logging(settings.log_level)
    factory = get_session_factory()
    async with factory() as session:
        organization = await get_organization_by_slug(session, settings.demo_org_slug)
        if organization is None:
            raise RuntimeError("Seed the demo clinic before starting the worker.")
        org_id = organization.id

    await asyncio.to_thread(get_predictor, "skin", models_dir=settings.models_dir)
    logging.getLogger("dermaguard.predictions").info("demo_prediction_worker_ready")
    while True:
        async with factory() as session:
            ran = await run_next_prediction(session, org_id=org_id, settings=settings)
        if once:
            return
        if not ran:
            await asyncio.sleep(2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--once", action="store_true", help="Process at most one queued prediction."
    )
    args = parser.parse_args()

    async def run_worker() -> None:
        try:
            await run(once=args.once)
        finally:
            await get_engine().dispose()

    try:
        asyncio.run(run_worker())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
