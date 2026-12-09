"""Draft plans and the local demo's clinic-wide access rules."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.repositories.cases import count_clinic_photos
from app.schemas.billing import BillingPreview, PricingCatalog, PricingPlan
from app.services.auth import AuthenticatedUser, set_tenant_scope


def pricing_catalog() -> PricingCatalog:
    return PricingCatalog(
        plans=[
            PricingPlan(code="single", scans=1, price_piastres=3_500),
            PricingPlan(code="starter", scans=25, price_piastres=82_500, users=3, storage_gb=5),
            PricingPlan(code="growth", scans=50, price_piastres=155_000, users=15, storage_gb=50),
            PricingPlan(code="pro", scans=150, price_piastres=435_000, users=60, storage_gb=250),
            PricingPlan(code="max", scans=300, price_piastres=810_000),
        ],
    )


async def get_billing_preview(
    session: AsyncSession, *, user: AuthenticatedUser, settings: Settings
) -> BillingPreview:
    await set_tenant_scope(session, user.org_id)
    photo_limit = settings.demo_photo_limit
    return BillingPreview(
        access_plan=settings.demo_access_plan,
        model_predictions=settings.demo_models_enabled,
        photo_limit=photo_limit,
        photos_used=await count_clinic_photos(session, org_id=user.org_id)
        if photo_limit is not None
        else None,
    )
