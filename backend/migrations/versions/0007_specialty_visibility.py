"""Store home-screen specialty preferences per clinic."""

import sqlalchemy as sa
from alembic import op

revision = "0007_specialty_visibility"
down_revision = "0006_specialty_review_access"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "clinic_specialty_visibility",
        sa.Column(
            "org_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("hidden_specialties", sa.JSON(), nullable=False),
    )
    op.execute("ALTER TABLE clinic_specialty_visibility ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE clinic_specialty_visibility FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_scope_clinic_specialty_visibility ON clinic_specialty_visibility "
        "USING (org_id = NULLIF(current_setting('app.current_org', true), '')::uuid) "
        "WITH CHECK (org_id = NULLIF(current_setting('app.current_org', true), '')::uuid)"
    )


def downgrade() -> None:
    op.drop_table("clinic_specialty_visibility")
