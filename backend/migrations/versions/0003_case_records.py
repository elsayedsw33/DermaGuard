"""Add tenant-owned cases, linked model records, reviews, and audit events."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_case_records"
down_revision: str | Sequence[str] | None = "0002_auth_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TENANT_TABLES = ("patients", "cases", "case_images", "predictions", "reviews", "audit_events")


def upgrade() -> None:
    op.create_unique_constraint(op.f("uq_users_user_org_id"), "users", ["org_id", "id"])

    op.create_table(
        "patients",
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("display_label", sa.String(length=100), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_patients_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_patients")),
        sa.UniqueConstraint("org_id", "id", name=op.f("uq_patients_patient_org_id")),
    )
    op.create_index(op.f("ix_patients_org_id"), "patients", ["org_id"], unique=False)

    op.create_table(
        "cases",
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("module_code", sa.String(length=80), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="draft", nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column("clinical_notes", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'processing', 'awaiting_review', 'reviewed', 'archived')",
            name=op.f("ck_cases_case_status"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_cases_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "patient_id"],
            ["patients.org_id", "patients.id"],
            name=op.f("fk_cases_case_patient_tenant_patients"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "created_by"],
            ["users.org_id", "users.id"],
            name=op.f("fk_cases_case_creator_tenant_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cases")),
        sa.UniqueConstraint("org_id", "id", name=op.f("uq_cases_case_org_id")),
    )
    op.create_index(op.f("ix_cases_org_created"), "cases", ["org_id", "created_at"], unique=False)
    op.create_index(op.f("ix_cases_org_patient"), "cases", ["org_id", "patient_id"], unique=False)
    op.create_index(op.f("ix_cases_org_status"), "cases", ["org_id", "status"], unique=False)

    op.create_table(
        "case_images",
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=24), server_default="photo", nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("mime", sa.String(length=100), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("size_bytes > 0", name=op.f("ck_case_images_case_image_size_positive")),
        sa.CheckConstraint(
            "width IS NULL OR width > 0", name=op.f("ck_case_images_case_image_width_positive")
        ),
        sa.CheckConstraint(
            "height IS NULL OR height > 0", name=op.f("ck_case_images_case_image_height_positive")
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_case_images_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "case_id"],
            ["cases.org_id", "cases.id"],
            name=op.f("fk_case_images_case_image_case_tenant_cases"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_images")),
        sa.UniqueConstraint("org_id", "id", name=op.f("uq_case_images_case_image_org_id")),
    )
    op.create_index(
        op.f("ix_case_images_org_case"), "case_images", ["org_id", "case_id"], unique=False
    )

    op.create_table(
        "predictions",
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("image_id", sa.Uuid(), nullable=True),
        sa.Column("model_version", sa.String(length=120), nullable=True),
        sa.Column("model_sha256", sa.String(length=64), nullable=True),
        sa.Column("input_sha256", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=24), server_default="queued", nullable=False),
        sa.Column("probabilities", sa.JSON(), nullable=True),
        sa.Column("top3", sa.JSON(), nullable=True),
        sa.Column("needs_specialist", sa.Boolean(), nullable=True),
        sa.Column("heatmap_key", sa.String(length=512), nullable=True),
        sa.Column("inference_ms", sa.Integer(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'completed', 'failed')",
            name=op.f("ck_predictions_prediction_status"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_predictions_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "case_id"],
            ["cases.org_id", "cases.id"],
            name=op.f("fk_predictions_prediction_case_tenant_cases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "image_id"],
            ["case_images.org_id", "case_images.id"],
            name=op.f("fk_predictions_prediction_image_tenant_case_images"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_predictions")),
        sa.UniqueConstraint("org_id", "id", name=op.f("uq_predictions_prediction_org_id")),
    )
    op.create_index(
        op.f("ix_predictions_org_case"), "predictions", ["org_id", "case_id"], unique=False
    )

    op.create_table(
        "reviews",
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("prediction_id", sa.Uuid(), nullable=True),
        sa.Column("reviewer_id", sa.Uuid(), nullable=False),
        sa.Column("decision", sa.String(length=24), nullable=False),
        sa.Column("final_diagnosis", sa.String(length=160), nullable=True),
        sa.Column("comments", sa.Text(), nullable=True),
        sa.Column("histopathology_result", sa.String(length=160), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "decision IN ('confirm', 'override', 'inconclusive')",
            name=op.f("ck_reviews_review_decision"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_reviews_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "case_id"],
            ["cases.org_id", "cases.id"],
            name=op.f("fk_reviews_review_case_tenant_cases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "prediction_id"],
            ["predictions.org_id", "predictions.id"],
            name=op.f("fk_reviews_review_prediction_tenant_predictions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "reviewer_id"],
            ["users.org_id", "users.id"],
            name=op.f("fk_reviews_review_reviewer_tenant_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reviews")),
        sa.UniqueConstraint("org_id", "case_id", name=op.f("uq_reviews_review_org_case")),
    )
    op.create_index(op.f("ix_reviews_org_case"), "reviews", ["org_id", "case_id"], unique=False)

    op.create_table(
        "audit_events",
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("entity_type", sa.String(length=40), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "action IN ('patient.create', 'patient.read', 'case.create', 'case.read', "
            "'case.list', 'review.submit')",
            name=op.f("ck_audit_events_audit_event_action"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_audit_events_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "actor_id"],
            ["users.org_id", "users.id"],
            name=op.f("fk_audit_events_audit_actor_tenant_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_events")),
    )
    op.create_index(
        op.f("ix_audit_events_org_created"), "audit_events", ["org_id", "created_at"], unique=False
    )
    op.create_index(
        op.f("ix_audit_events_org_entity"),
        "audit_events",
        ["org_id", "entity_type", "entity_id"],
        unique=False,
    )

    op.execute(
        "CREATE FUNCTION prevent_audit_event_mutation() RETURNS trigger "
        "LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'audit events are immutable'; END; $$"
    )
    op.execute(
        "CREATE TRIGGER audit_events_immutable BEFORE UPDATE OR DELETE ON audit_events "
        "FOR EACH ROW EXECUTE FUNCTION prevent_audit_event_mutation()"
    )

    for table_name in _TENANT_TABLES:
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_scope_{table_name} ON {table_name} "
            "USING (org_id = current_setting('app.current_org', true)::uuid) "
            "WITH CHECK (org_id = current_setting('app.current_org', true)::uuid)"
        )


def downgrade() -> None:
    for table_name in reversed(_TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS tenant_scope_{table_name} ON {table_name}")
    op.execute("DROP TRIGGER IF EXISTS audit_events_immutable ON audit_events")
    op.execute("DROP FUNCTION IF EXISTS prevent_audit_event_mutation()")
    op.drop_index(op.f("ix_audit_events_org_entity"), table_name="audit_events")
    op.drop_index(op.f("ix_audit_events_org_created"), table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index(op.f("ix_reviews_org_case"), table_name="reviews")
    op.drop_table("reviews")
    op.drop_index(op.f("ix_predictions_org_case"), table_name="predictions")
    op.drop_table("predictions")
    op.drop_index(op.f("ix_case_images_org_case"), table_name="case_images")
    op.drop_table("case_images")
    op.drop_index(op.f("ix_cases_org_status"), table_name="cases")
    op.drop_index(op.f("ix_cases_org_patient"), table_name="cases")
    op.drop_index(op.f("ix_cases_org_created"), table_name="cases")
    op.drop_table("cases")
    op.drop_index(op.f("ix_patients_org_id"), table_name="patients")
    op.drop_table("patients")
    op.drop_constraint(op.f("uq_users_user_org_id"), "users", type_="unique")
