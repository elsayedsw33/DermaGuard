"""Store optional names and specialty membership for new demo patients."""

import sqlalchemy as sa
from alembic import op

revision = "0005_demo_specialties"
down_revision = "0004_prediction_details"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("patients", sa.Column("display_name", sa.String(100), nullable=True))
    op.add_column("patients", sa.Column("module_code", sa.String(80), nullable=True))


def downgrade() -> None:
    op.drop_column("patients", "module_code")
    op.drop_column("patients", "display_name")
