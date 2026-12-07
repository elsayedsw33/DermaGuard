"""Tests for the shared persistence base contract."""

from datetime import UTC

from app.db.base import Base, utc_now
from app.models.auth import AuthIpLimit
from sqlalchemy import DateTime, Uuid
from sqlalchemy.orm import Mapped, mapped_column


class ExampleEntity(Base):
    """Small test-only entity to verify inherited base columns."""

    __tablename__ = "example_entities"

    name: Mapped[str] = mapped_column()


def test_base_entities_have_uuid_primary_key_and_utc_timestamps() -> None:
    """Mapped entities inherit UUID identity and timezone-aware timestamps."""

    columns = ExampleEntity.__table__.c
    assert isinstance(columns.id.type, Uuid)
    assert columns.id.default is not None
    assert callable(columns.id.default.arg)
    assert columns.id.default.arg.__name__ == "uuid4"
    assert columns.created_at.nullable is False
    assert isinstance(columns.created_at.type, DateTime)
    assert columns.created_at.type.timezone is True
    assert columns.created_at.default is not None
    assert columns.updated_at.type.timezone is True
    assert columns.updated_at.default is not None
    assert utc_now().tzinfo == UTC


def test_auth_throttle_mapping_matches_its_migration() -> None:
    table = Base.metadata.tables["auth_ip_limits"]
    assert table is AuthIpLimit.__table__
    assert set(table.columns.keys()) == {
        "ip_hash",
        "failed_count",
        "window_started_at",
        "locked_until",
    }
    assert list(table.primary_key.columns.keys()) == ["ip_hash"]
