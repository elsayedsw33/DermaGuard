"""Preserve staged prediction versions and decision flags."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_prediction_details"
down_revision: str | Sequence[str] | None = "0003_case_records"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("predictions", sa.Column("details", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("predictions", "details")
