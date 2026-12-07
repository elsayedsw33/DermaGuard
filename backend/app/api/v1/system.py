"""System health and readiness endpoints."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["system"])


class SystemStatus(BaseModel):
    """Basic liveness or readiness status."""

    status: Literal["ok", "ready"]


@router.get("/health", response_model=SystemStatus)
async def health() -> SystemStatus:
    """Report that the API process can respond to HTTP requests."""

    return SystemStatus(status="ok")


@router.get("/ready", response_model=SystemStatus)
async def ready() -> SystemStatus:
    """Report that the API has loaded its configuration and can accept traffic."""

    return SystemStatus(status="ready")
