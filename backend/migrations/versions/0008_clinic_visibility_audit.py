"""Record changes to clinic specialty preferences without changing the case audit log."""

import sqlalchemy as sa
from alembic import op

revision = "0008_clinic_visibility_audit"
down_revision = "0007_specialty_visibility"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "clinic_visibility_changes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("hidden_specialties", sa.JSON(), nullable=False),
        sa.Column("request_id", sa.String(64), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "actor_id"],
            ["users.org_id", "users.id"],
            name="clinic_visibility_actor",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_clinic_visibility_changes_org_created",
        "clinic_visibility_changes",
        ["org_id", "created_at"],
    )
    op.execute("ALTER TABLE clinic_visibility_changes ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE clinic_visibility_changes FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_scope_clinic_visibility_changes ON clinic_visibility_changes "
        "USING (org_id = NULLIF(current_setting('app.current_org', true), '')::uuid) "
        "WITH CHECK (org_id = NULLIF(current_setting('app.current_org', true), '')::uuid)"
    )


def downgrade() -> None:
    op.drop_table("clinic_visibility_changes")
