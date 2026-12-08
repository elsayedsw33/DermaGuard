"""Clinic, user, and authentication-session persistence."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, DatabaseModel

UserRole = Literal["clinician", "staff"]


class Organization(Base):
    """The clinic that owns demo users and future case records."""

    __tablename__ = "organizations"
    __table_args__ = (UniqueConstraint("slug", name="organization_slug"),)

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)


class User(Base):
    """A clinic-scoped staff account with a password hash and role."""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("org_id", "email", name="user_org_email"),
        UniqueConstraint("org_id", "id", name="user_org_id"),
        CheckConstraint("role IN ('clinician', 'staff')", name="user_role"),
        Index("ix_users_org_id", "org_id"),
    )

    org_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ClinicReviewAdmin(Base):
    """Explicit clinic grant to manage specialty review assignments."""

    __tablename__ = "clinic_review_admins"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "user_id"],
            ["users.org_id", "users.id"],
            name="clinic_review_admin_user",
            ondelete="CASCADE",
        ),
        UniqueConstraint("org_id", "user_id", name="clinic_review_admin_membership"),
    )

    org_id: Mapped[UUID] = mapped_column(nullable=False)
    user_id: Mapped[UUID] = mapped_column(nullable=False)


class ClinicSpecialtyVisibility(DatabaseModel):
    """One set of home-screen specialty preferences per clinic."""

    __tablename__ = "clinic_specialty_visibility"

    org_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    hidden_specialties: Mapped[list[str]] = mapped_column(JSON, nullable=False)


class ClinicVisibilityChange(Base):
    """Append-only record of an administrator saving specialty visibility."""

    __tablename__ = "clinic_visibility_changes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "actor_id"],
            ["users.org_id", "users.id"],
            name="clinic_visibility_actor",
            ondelete="RESTRICT",
        ),
        Index("ix_clinic_visibility_changes_org_created", "org_id", "created_at"),
    )

    org_id: Mapped[UUID] = mapped_column(nullable=False)
    actor_id: Mapped[UUID] = mapped_column(nullable=False)
    hidden_specialties: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(64))


class SpecialtyAssignment(Base):
    """A grant and its revocation, retained for the clinic's assignment history."""

    __tablename__ = "specialty_assignments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "doctor_id"],
            ["users.org_id", "users.id"],
            name="specialty_assignment_doctor",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["org_id", "assigned_by"],
            ["users.org_id", "users.id"],
            name="specialty_assignment_grantor",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["org_id", "revoked_by"],
            ["users.org_id", "users.id"],
            name="specialty_assignment_revoker",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_active_specialty_assignment",
            "org_id",
            "doctor_id",
            "specialty",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
            sqlite_where=text("revoked_at IS NULL"),
        ),
    )

    org_id: Mapped[UUID] = mapped_column(nullable=False)
    doctor_id: Mapped[UUID] = mapped_column(nullable=False)
    specialty: Mapped[str] = mapped_column(String(80), nullable=False)
    assigned_by: Mapped[UUID] = mapped_column(nullable=False)
    revoked_by: Mapped[UUID | None] = mapped_column(nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RefreshSession(Base):
    """A rotating refresh credential stored only as a SHA-256 digest."""

    __tablename__ = "refresh_sessions"
    __table_args__ = (
        Index("ix_refresh_sessions_org_id", "org_id"),
        Index("ix_refresh_sessions_user_id", "user_id"),
    )

    org_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    csrf_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaced_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("refresh_sessions.id", ondelete="SET NULL")
    )


class AuthIpLimit(DatabaseModel):
    """Per-IP authentication failure window, keyed by a one-way digest."""

    __tablename__ = "auth_ip_limits"

    ip_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
