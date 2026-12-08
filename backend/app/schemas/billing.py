"""Public draft pricing and local clinic access contracts."""

from typing import Literal

from pydantic import BaseModel

PlanCode = Literal["free", "starter", "clinic", "hospital", "enterprise"]
DemoAccessPlan = Literal["free", "paid_demo"]


class PricingPlan(BaseModel):
    code: PlanCode
    monthly_piastres: int | None = None
    yearly_piastres: int | None = None
    users: int | None = None
    analyses_per_month: int | None = None
    storage_gb: int | None = None
    model_predictions: bool


class PricingCatalog(BaseModel):
    free_photo_limit: int
    plans: list[PricingPlan]


class BillingPreview(BaseModel):
    access_plan: DemoAccessPlan
    model_predictions: bool
    photo_limit: int | None
    photos_used: int | None
