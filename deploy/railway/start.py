"""Start the hosted synthetic demo after checking its runtime configuration."""

import asyncio
import os
import sys

from app.core.config import get_settings
from app.db.session import get_engine
from sqlalchemy import text


async def check_database_role() -> None:
    engine = get_engine()
    try:
        async with engine.connect() as connection:
            restricted = await connection.scalar(
                text(
                    "SELECT NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb) "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            )
            if restricted is not True:
                raise RuntimeError("Use a restricted PostgreSQL role for the hosted demo.")
    finally:
        await engine.dispose()


def main() -> None:
    service = sys.argv[1]
    settings = get_settings()
    if settings.app_env != "development" or not settings.demo_models_enabled:
        raise RuntimeError("Enable the synthetic demo and its models in Railway Variables.")
    if not settings.s3_endpoint.startswith("https://"):
        raise RuntimeError("Use an HTTPS endpoint for private demo objects.")

    if service == "api":
        if not settings.auth_cookies_secure:
            raise RuntimeError("Enable secure cookies for the hosted API.")
        if (
            len(settings.secret_key) < 32
            or settings.secret_key == "development-only-change-this-secret"
        ):
            raise RuntimeError("Set a unique signing key in Railway Variables.")
        arguments = [
            "uvicorn",
            "app.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            os.environ.get("PORT", "8000"),
            "--no-access-log",
        ]
    elif service == "worker":
        arguments = ["app.workers.predictions", "--require-models"]
    else:
        raise RuntimeError("Unknown demo service.")
    asyncio.run(check_database_role())
    os.execv(sys.executable, [sys.executable, "-m", *arguments])


if __name__ == "__main__":
    main()
