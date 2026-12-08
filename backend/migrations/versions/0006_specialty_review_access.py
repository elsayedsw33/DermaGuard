"""Add clinic admin grants and audited specialty review assignments."""

import sqlalchemy as sa
from alembic import op

revision = "0006_specialty_review_access"
down_revision = "0005_demo_specialties"
branch_labels = None
depends_on = None


def _timestamps() -> tuple[sa.Column[object], sa.Column[object]]:
    return (
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )


def upgrade() -> None:
    op.create_table(
        "clinic_review_admins",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["org_id", "user_id"],
            ["users.org_id", "users.id"],
            name="fk_clinic_review_admins_clinic_review_admin_user_users",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "org_id", "user_id", name="uq_clinic_review_admins_clinic_review_admin_membership"
        ),
    )
    op.create_table(
        "specialty_assignments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("doctor_id", sa.Uuid(), nullable=False),
        sa.Column("specialty", sa.String(80), nullable=False),
        sa.Column("assigned_by", sa.Uuid(), nullable=False),
        sa.Column("revoked_by", sa.Uuid(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["org_id", "doctor_id"],
            ["users.org_id", "users.id"],
            name="fk_specialty_assignments_specialty_assignment_doctor_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "assigned_by"],
            ["users.org_id", "users.id"],
            name="fk_specialty_assignments_specialty_assignment_grantor_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "revoked_by"],
            ["users.org_id", "users.id"],
            name="fk_specialty_assignments_specialty_assignment_revoker_users",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_active_specialty_assignment",
        "specialty_assignments",
        ["org_id", "doctor_id", "specialty"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    for table in ("clinic_review_admins", "specialty_assignments"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_scope_{table} ON {table} "
            "USING (org_id = current_setting('app.current_org', true)::uuid) "
            "WITH CHECK (org_id = current_setting('app.current_org', true)::uuid)"
        )
    op.drop_constraint(op.f("ck_reviews_review_decision"), "reviews", type_="check")
    op.create_check_constraint(
        op.f("ck_reviews_review_decision"),
        "reviews",
        "decision IN ('confirm', 'override', 'inconclusive', 'accept', 'decline')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_reviews_review_decision"), "reviews", type_="check")
    op.create_check_constraint(
        op.f("ck_reviews_review_decision"),
        "reviews",
        "decision IN ('confirm', 'override', 'inconclusive')",
    )
    op.drop_table("specialty_assignments")
    op.drop_table("clinic_review_admins")
