"""Clinic login, logout, current-user, and refresh endpoints."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.core.config import Settings
from app.db.session import get_session
from app.schemas.auth import LoginRequest, TokenResponse, UserSummary
from app.services import auth as auth_service
from app.services.auth import AuthenticatedUser, TokenGrant

router = APIRouter(tags=["auth"])
logger = logging.getLogger("dermaguard.auth")
_COOKIE_PATH = "/api/v1/auth"
_REFRESH_COOKIE = "dg_refresh"
_CSRF_COOKIE = "dg_csrf"


def _token_response(grant: TokenGrant) -> TokenResponse:
    """Build the public access-token response without exposing refresh secrets."""

    return TokenResponse(
        access_token=grant.access_token,
        csrf_token=grant.csrf_cookie,
        expires_in=grant.expires_in,
        user=UserSummary(
            id=grant.user.id,
            organization_id=grant.user.org_id,
            organization_name=grant.user.organization_name,
            email=grant.user.email,
            role=grant.user.role,
        ),
    )


def _set_auth_cookies(response: Response, grant: TokenGrant, settings: Settings) -> None:
    max_age = settings.refresh_token_days * 24 * 60 * 60
    response.set_cookie(
        _REFRESH_COOKIE,
        grant.refresh_cookie,
        max_age=max_age,
        httponly=True,
        secure=settings.auth_cookies_secure,
        samesite="strict",
        path=_COOKIE_PATH,
    )
    response.set_cookie(
        _CSRF_COOKIE,
        grant.csrf_cookie,
        max_age=max_age,
        httponly=False,
        secure=settings.auth_cookies_secure,
        samesite="strict",
        path=_COOKIE_PATH,
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    for cookie_name in (_REFRESH_COOKIE, _CSRF_COOKIE):
        response.delete_cookie(
            cookie_name,
            secure=settings.auth_cookies_secure,
            httponly=cookie_name == _REFRESH_COOKIE,
            samesite="strict",
            path=_COOKIE_PATH,
        )


@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TokenResponse:
    """Authenticate a seeded demo user and set refresh/CSRF cookies."""

    settings: Settings = request.app.state.settings
    client_ip = request.client.host if request.client else "unknown"
    grant = await auth_service.login(
        session,
        settings=settings,
        email=body.email,
        password=body.password,
        client_ip=client_ip,
        request_id=getattr(request.state, "request_id", None),
    )
    _set_auth_cookies(response, grant, settings)
    return _token_response(grant)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TokenResponse:
    """Rotate the refresh cookie after double-submit CSRF validation."""

    settings: Settings = request.app.state.settings
    grant = await auth_service.refresh(
        session,
        settings=settings,
        refresh_cookie=request.cookies.get(_REFRESH_COOKIE),
        csrf_cookie=request.cookies.get(_CSRF_COOKIE),
        csrf_header=request.headers.get("x-csrf-token"),
    )
    _set_auth_cookies(response, grant, settings)
    return _token_response(grant)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    """Revoke the current refresh session and clear auth cookies."""

    settings: Settings = request.app.state.settings
    await auth_service.logout(
        session,
        refresh_cookie=request.cookies.get(_REFRESH_COOKIE),
        csrf_cookie=request.cookies.get(_CSRF_COOKIE),
        csrf_header=request.headers.get("x-csrf-token"),
    )
    _clear_auth_cookies(response, settings)
    logger.info(
        "authentication_logged_out",
        extra={"request_id": getattr(request.state, "request_id", None)},
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserSummary)
async def current_user(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> UserSummary:
    """Return the current user's public account and role details."""

    return UserSummary(
        id=user.id,
        organization_id=user.org_id,
        organization_name=user.organization_name,
        email=user.email,
        role=user.role,
    )
