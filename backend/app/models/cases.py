"""Tenant-owned patient, case, image metadata, prediction, and review records."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Patient(Base):
    """Minimal clinic patient reference for case ownership."""

    __tablename__ = "patients"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="patient_org_id"),
        Index("ix_patients_org_id", "org_id"),
    )

    org_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    display_label: Mapped[str] = mapped_column(String(100), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(100))
    module_code: Mapped[str | None] = mapped_column(String(80))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Case(Base):
    """A clinic-owned case and its module-defined metadata."""

    __tablename__ = "cases"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "patient_id"],
            ["patients.org_id", "patients.id"],
            name="case_patient_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["org_id", "created_by"],
            ["users.org_id", "users.id"],
            name="case_creator_tenant",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("org_id", "id", name="case_org_id"),
        CheckConstraint(
            "status IN ('draft', 'processing', 'awaiting_review', 'reviewed', 'archived')",
            name="case_status",
        ),
        Index("ix_cases_org_created", "org_id", "created_at"),
        Index("ix_cases_org_patient", "org_id", "patient_id"),
        Index("ix_cases_org_status", "org_id", "status"),
    )

    org_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    patient_id: Mapped[UUID] = mapped_column(nullable=False)
    module_code: Mapped[str] = mapped_column(String(80), nullable=False)
    created_by: Mapped[UUID] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict)
    clinical_notes: Mapped[str | None] = mapped_column(Text)


class CaseImage(Base):
    """Private object-storage reference and validated image metadata."""

    __tablename__ = "case_images"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "case_id"],
            ["cases.org_id", "cases.id"],
            name="case_image_case_tenant",
            ondelete="CASCADE",
        ),
        UniqueConstraint("org_id", "id", name="case_image_org_id"),
        CheckConstraint("size_bytes > 0", name="case_image_size_positive"),
        CheckConstraint("width IS NULL OR width > 0", name="case_image_width_positive"),
        CheckConstraint("height IS NULL OR height > 0", name="case_image_height_positive"),
        Index("ix_case_images_org_case", "org_id", "case_id"),
    )

    org_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    case_id: Mapped[UUID] = mapped_column(nullable=False)
    kind: Mapped[str] = mapped_column(String(24), default="photo", nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256: Mapped[str | None] = mapped_column(String(64))
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    mime: Mapped[str] = mapped_column(String(100), nullable=False)


class Prediction(Base):
    """Immutable AI output record attached to a case."""

    __tablename__ = "predictions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "case_id"],
            ["cases.org_id", "cases.id"],
            name="prediction_case_tenant",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "image_id"],
            ["case_images.org_id", "case_images.id"],
            name="prediction_image_tenant",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('queued', 'processing', 'completed', 'failed')", name="prediction_status"
        ),
        UniqueConstraint("org_id", "id", name="prediction_org_id"),
        Index("ix_predictions_org_case", "org_id", "case_id"),
    )

    org_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    case_id: Mapped[UUID] = mapped_column(nullable=False)
    image_id: Mapped[UUID | None] = mapped_column(nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(120))
    model_sha256: Mapped[str | None] = mapped_column(String(64))
    input_sha256: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24), default="queued", nullable=False)
    probabilities: Mapped[dict[str, float] | None] = mapped_column(JSON)
    top3: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    needs_specialist: Mapped[bool | None] = mapped_column()
    heatmap_key: Mapped[str | None] = mapped_column(String(512))
    inference_ms: Mapped[int | None] = mapped_column(Integer)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Review(Base):
    """Separate clinician decision; it never changes the prediction row."""

    __tablename__ = "reviews"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "case_id"],
            ["cases.org_id", "cases.id"],
            name="review_case_tenant",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "prediction_id"],
            ["predictions.org_id", "predictions.id"],
            name="review_prediction_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["org_id", "reviewer_id"],
            ["users.org_id", "users.id"],
            name="review_reviewer_tenant",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("org_id", "case_id", name="review_org_case"),
        CheckConstraint(
            "decision IN ('confirm', 'override', 'inconclusive', 'accept', 'decline')",
            name="review_decision",
        ),
        Index("ix_reviews_org_case", "org_id", "case_id"),
    )

    org_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    case_id: Mapped[UUID] = mapped_column(nullable=False)
    prediction_id: Mapped[UUID | None] = mapped_column(nullable=True)
    reviewer_id: Mapped[UUID] = mapped_column(nullable=False)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    final_diagnosis: Mapped[str | None] = mapped_column(String(160))
    comments: Mapped[str | None] = mapped_column(Text)
    histopathology_result: Mapped[str | None] = mapped_column(String(160))
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AuditEvent(Base):
    """Append-only tenant audit event for sensitive patient and case operations."""

    __tablename__ = "audit_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "actor_id"],
            ["users.org_id", "users.id"],
            name="audit_actor_tenant",
            ondelete="RESTRICT",
        ),
        Index("ix_audit_events_org_created", "org_id", "created_at"),
        Index("ix_audit_events_org_entity", "org_id", "entity_type", "entity_id"),
        CheckConstraint(
            "action IN ('patient.create', 'patient.read', 'case.create', "
            "'case.read', 'case.list', 'review.submit', 'case.visit_notes.update', 'case.archive')",
            name="audit_event_action",
        ),
    )

    org_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    actor_id: Mapped[UUID | None] = mapped_column(nullable=True)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_id: Mapped[UUID] = mapped_column(nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(64))
    ip_address: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(512))
