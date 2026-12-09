"""Public draft pricing and local clinic access contracts."""

from typing import Literal

from pydantic import BaseModel, PositiveInt

PlanCode = Literal["single", "starter", "growth", "pro", "max"]
DemoAccessPlan = Literal["free", "paid_demo"]


class PricingPlan(BaseModel):
    code: PlanCode
    scans: PositiveInt
    price_piastres: PositiveInt
    users: PositiveInt | None = None
    storage_gb: PositiveInt | None = None


class PricingCatalog(BaseModel):
    plans: list[PricingPlan]


class BillingPreview(BaseModel):
    access_plan: DemoAccessPlan
    model_predictions: bool
    photo_limit: int | None
    photos_used: int | None
