"""Record case archives in the append-only audit log."""

from alembic import op

revision = "0010_case_archive_audit"
down_revision = "0009_case_visit_notes_audit"
branch_labels = None
depends_on = None

_TABLE = "audit_events"
_CONSTRAINT = "ck_audit_events_audit_event_action"
_PREVIOUS_ACTIONS = (
    "'patient.create', 'patient.read', 'case.create', 'case.read', 'case.list', "
    "'review.submit', 'case.visit_notes.update'"
)


def upgrade() -> None:
    op.drop_constraint(op.f(_CONSTRAINT), _TABLE, type_="check")
    op.create_check_constraint(
        op.f(_CONSTRAINT), _TABLE, f"action IN ({_PREVIOUS_ACTIONS}, 'case.archive')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_CONSTRAINT), _TABLE, type_="check")
    # Keep archived-case audit entries while applying the older rule to future writes.
    op.create_check_constraint(
        op.f(_CONSTRAINT), _TABLE, f"action IN ({_PREVIOUS_ACTIONS})", postgresql_not_valid=True
    )
