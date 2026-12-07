"""Reusable authentication and role-authorization dependencies."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import ApiProblemError
from app.db.session import get_session
from app.services.auth import AuthenticatedUser, authenticate_access_token


async def get_current_user(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> AuthenticatedUser:
    """Resolve the bearer token to an active clinic user and session."""

    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise ApiProblemError(401)
    settings: Settings = request.app.state.settings
    return await authenticate_access_token(session, settings=settings, token=token)


def require_roles(*allowed_roles: str) -> Callable[..., Awaitable[AuthenticatedUser]]:
    """Return a FastAPI dependency that enforces a clinic role."""

    async def dependency(
        user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    ) -> AuthenticatedUser:
        if user.role not in allowed_roles:
            raise ApiProblemError(403)
        return user

    return dependency
