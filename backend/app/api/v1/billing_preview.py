"""Read-only endpoints for pricing and the synthetic billing preview."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.core.config import Settings
from app.core.errors import ApiProblemError
from app.db.session import get_session
from app.schemas.billing import BillingPreview, PricingCatalog
from app.services import billing_preview
from app.services.auth import AuthenticatedUser

router = APIRouter(tags=["billing preview"])


def _preview_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    if settings.app_env not in {"development", "test"}:
        raise ApiProblemError(404)
    return settings


@router.get("/plans", response_model=PricingCatalog)
async def plans(settings: Annotated[Settings, Depends(_preview_settings)]) -> PricingCatalog:
    return billing_preview.pricing_catalog(settings)


@router.get("/status", response_model=BillingPreview)
async def subscription_status(
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(_preview_settings)],
) -> BillingPreview:
    response.headers["Cache-Control"] = "private, no-store"
    return await billing_preview.get_billing_preview(session, user=user, settings=settings)
