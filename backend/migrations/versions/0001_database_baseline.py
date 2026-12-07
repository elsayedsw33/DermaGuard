"""Establish the migration baseline before application tables are introduced."""

from collections.abc import Sequence

revision: str = "0001_database_baseline"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the initial migration marker; domain tables arrive in later tasks."""


def downgrade() -> None:
    """Remove the initial migration marker."""
