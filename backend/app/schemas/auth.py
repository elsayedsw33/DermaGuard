"""Authentication API schemas."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

Role = Literal["clinician", "staff"]


class LoginRequest(BaseModel):
    """Credentials for a seeded clinic account."""

    model_config = ConfigDict(str_strip_whitespace=False)

    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        """Trim and normalize the account email without touching password bytes."""

        normalized = value.strip().lower()
        if "@" not in normalized or normalized.startswith("@") or normalized.endswith("@"):
            raise ValueError("A valid email address is required.")
        return normalized


class UserSummary(BaseModel):
    """Public non-sensitive account details."""

    id: UUID
    organization_id: UUID
    organization_name: str
    email: str
    role: Role


class TokenResponse(BaseModel):
    """Access credential, CSRF header value, and current user details."""

    access_token: str
    csrf_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserSummary
