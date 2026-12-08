"""Draft plans and the local demo's clinic-wide access rules."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.repositories.cases import count_clinic_photos
from app.schemas.billing import BillingPreview, PricingCatalog, PricingPlan
from app.services.auth import AuthenticatedUser, set_tenant_scope


def pricing_catalog(settings: Settings) -> PricingCatalog:
    return PricingCatalog(
        free_photo_limit=settings.demo_free_photo_limit,
        plans=[
            PricingPlan(
                code="free", monthly_piastres=0, yearly_piastres=0, model_predictions=False
            ),
            PricingPlan(
                code="starter",
                monthly_piastres=250_000,
                yearly_piastres=2_500_000,
                users=3,
                analyses_per_month=100,
                storage_gb=5,
                model_predictions=True,
            ),
            PricingPlan(
                code="clinic",
                monthly_piastres=1_000_000,
                yearly_piastres=10_000_000,
                users=15,
                analyses_per_month=750,
                storage_gb=50,
                model_predictions=True,
            ),
            PricingPlan(
                code="hospital",
                monthly_piastres=3_000_000,
                yearly_piastres=30_000_000,
                users=60,
                analyses_per_month=4_000,
                storage_gb=250,
                model_predictions=True,
            ),
            PricingPlan(code="enterprise", model_predictions=True),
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
