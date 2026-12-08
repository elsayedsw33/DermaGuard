"""Allow the audit log to record edits to saved case visit notes."""

from alembic import op

revision = "0009_case_visit_notes_audit"
down_revision = "0008_clinic_visibility_audit"
branch_labels = None
depends_on = None

_TABLE = "audit_events"
_CONSTRAINT = "ck_audit_events_audit_event_action"
_PREVIOUS_ACTIONS = (
    "'patient.create', 'patient.read', 'case.create', 'case.read', 'case.list', 'review.submit'"
)


def upgrade() -> None:
    op.drop_constraint(op.f(_CONSTRAINT), _TABLE, type_="check")
    op.create_check_constraint(
        op.f(_CONSTRAINT), _TABLE, f"action IN ({_PREVIOUS_ACTIONS}, 'case.visit_notes.update')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_CONSTRAINT), _TABLE, type_="check")
    # Enforce the older action list for future writes while preserving the audit trail.
    op.create_check_constraint(
        op.f(_CONSTRAINT), _TABLE, f"action IN ({_PREVIOUS_ACTIONS})", postgresql_not_valid=True
    )
