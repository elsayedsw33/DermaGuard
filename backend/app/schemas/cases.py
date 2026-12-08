"""Request and response schemas for clinic case records."""

from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

CaseStatus = Literal["draft", "processing", "awaiting_review", "reviewed", "archived"]
PredictionStatus = Literal["queued", "processing", "completed", "failed"]
ReviewDecision = Literal["confirm", "override", "inconclusive", "accept", "decline"]
DemoSampleId = Literal["01", "02"]
DemoSpecialty = Literal[
    "skin",
    "brain_mri",
    "chest",
    "dental",
    "cardiology",
    "orthopedics",
    "ophthalmology",
    "ent",
    "gastroenterology",
    "womens_health",
    "urology",
    "pediatrics",
    "endocrinology",
    "oncology",
    "emergency",
    "primary_care",
]


def _normalize_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


UtcDatetime = Annotated[datetime, AfterValidator(_normalize_utc)]


class PatientCreate(BaseModel):
    """Create a minimum patient reference for demo cases; do not use real names."""

    display_label: str = Field(min_length=5, max_length=32, pattern=r"^SYN-[A-Z0-9-]+$")

    @field_validator("display_label", mode="before")
    @classmethod
    def clean_display_label(cls, value: str) -> str:
        return value.strip().upper()


class PatientSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    display_label: str
    display_name: str | None = None


class DemoPatientCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    submission_id: UUID
    display_name: str = Field(min_length=1, max_length=100)


class CaseCreate(BaseModel):
    patient_id: UUID
    module_code: str = Field(min_length=1, max_length=80, pattern=r"^[a-z][a-z0-9_]*$")
    metadata: dict[str, Any] = Field(default_factory=dict)
    clinical_notes: str | None = Field(default=None, max_length=4000)


class CaseSummary(BaseModel):
    id: UUID
    patient_id: UUID
    module_code: str
    status: CaseStatus
    created_at: UtcDatetime


class CaseHistoryEntry(BaseModel):
    id: UUID
    patient_reference: str
    patient_name: str
    status: CaseStatus
    created_at: UtcDatetime


class VisitNotes(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    summary: str | None = Field(default=None, min_length=1, max_length=1000)
    prescription: str | None = Field(default=None, min_length=1, max_length=1500)


class DemoVisitDetails(VisitNotes):
    visit_date: date | None = None
    examining_doctor: str | None = Field(default=None, min_length=1, max_length=100)


class VisitNotesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    previous: VisitNotes
    notes: VisitNotes


class PatientVisit(BaseModel):
    id: UUID
    module_code: str
    status: CaseStatus
    created_at: UtcDatetime
    visit: DemoVisitDetails | None = None


class PatientTimeline(BaseModel):
    patient: PatientSummary
    visits: list[PatientVisit]


class DemoCaseIntake(BaseModel):
    """Save one synthetic case and its optional visit details."""

    model_config = ConfigDict(extra="forbid")

    submission_id: UUID
    patient_id: UUID
    metadata: dict[str, StrictInt | StrictFloat | StrictStr] = Field(
        default_factory=dict, max_length=3
    )
    visit: DemoVisitDetails | None = None


class DemoCaseSubmission(DemoCaseIntake):
    sample_id: DemoSampleId


class DemoMetadataField(BaseModel):
    """JSON Schema properties supported by the synthetic metadata form."""

    type: Literal["integer", "number", "string"]
    enum: list[str] | None = None
    minimum: float | None = None
    maximum: float | None = None
    exclusiveMinimum: float | None = None


class DemoMetadataSchema(BaseModel):
    properties: dict[str, DemoMetadataField]


class DemoCaseOptions(BaseModel):
    patients: list[PatientSummary]
    sample_ids: list[DemoSampleId]
    metadata_schema: DemoMetadataSchema
    max_photo_bytes: int
    image_mime_types: list[str]
    image_required: bool
    photo_slots_remaining: int | None
    model_predictions_enabled: bool


class ImageMetadataSummary(BaseModel):
    id: UUID
    kind: str
    sha256: str | None
    width: int | None
    height: int | None
    size_bytes: int
    mime: str
    created_at: datetime


class CaseImageUrl(BaseModel):
    url: str
    expires_in: int


class PredictionModelVersion(BaseModel):
    version: str
    sha256: str


class PredictionDetails(BaseModel):
    stages: list[str]
    model_versions: dict[str, PredictionModelVersion]
    high_risk_alert: bool


class PredictionSummary(BaseModel):
    id: UUID
    image_id: UUID | None = None
    status: PredictionStatus
    model_version: str | None
    model_sha256: str | None
    input_sha256: str | None
    probabilities: dict[str, float] | None
    top3: list[dict[str, Any]] | None
    details: PredictionDetails | None = None
    needs_specialist: bool | None
    heatmap_available: bool
    inference_ms: int | None
    completed_at: datetime | None


class ReviewCreate(BaseModel):
    prediction_id: UUID | None = None
    decision: ReviewDecision
    final_diagnosis: str | None = Field(default=None, max_length=160)
    comments: str | None = Field(default=None, max_length=4000)
    histopathology_result: str | None = Field(default=None, max_length=160)

    @model_validator(mode="after")
    def require_override_diagnosis(self) -> "ReviewCreate":
        if self.prediction_id is None and self.decision not in {"accept", "decline"}:
            raise ValueError("An AI review requires a prediction.")
        if self.decision == "override" and not (self.final_diagnosis or "").strip():
            raise ValueError("An override requires a final diagnosis.")
        return self


class ReviewSummary(BaseModel):
    id: UUID
    prediction_id: UUID | None
    reviewer_id: UUID
    decision: ReviewDecision
    final_diagnosis: str | None
    comments: str | None
    histopathology_result: str | None
    reviewed_at: datetime


class CaseDetail(BaseModel):
    id: UUID
    patient: PatientSummary
    module_code: str
    status: CaseStatus
    metadata: dict[str, Any]
    clinical_notes: str | None
    created_by: UUID
    created_at: datetime
    images: list[ImageMetadataSummary]
    predictions: list[PredictionSummary]
    review: ReviewSummary | None
    can_review: bool
    can_edit_visit_notes: bool
    model_predictions_enabled: bool
