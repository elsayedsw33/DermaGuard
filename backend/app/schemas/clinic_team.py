"""Clinic review management API contracts."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from app.schemas.cases import DemoSpecialty


class ReviewAdminAccess(BaseModel):
    allowed: bool


class ClinicDoctor(BaseModel):
    id: UUID
    email: str
    specialties: list[DemoSpecialty]


class AssignmentChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assigned: StrictBool


class AssignmentStatus(BaseModel):
    assigned: bool


class SpecialtyVisibility(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hidden_specialties: list[DemoSpecialty] = Field(max_length=16)

    @field_validator("hidden_specialties")
    @classmethod
    def unique_specialties(cls, value: list[DemoSpecialty]) -> list[DemoSpecialty]:
        if len(value) != len(set(value)):
            raise ValueError("Each specialty may appear once.")
        return value
