"""Fresh-setup demo seed is synthetic, complete, and safe to rerun."""

import struct
from pathlib import Path

import pytest
from app.core.config import Settings
from app.db.base import Base
from app.models.auth import Organization, User
from app.models.cases import AuditEvent, Case, Patient, Prediction
from app.seed_demo import seed_demo
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _assert_sample_images() -> None:
    image_dir = Path(__file__).resolve().parents[2] / "docs" / "demo" / "images"
    image_paths = sorted(image_dir.glob("synthetic-lesion-example-*.png"))
    assert len(image_paths) == 2
    for image_path in image_paths:
        image_bytes = image_path.read_bytes()
        assert image_bytes.startswith(b"\x89PNG\r\n\x1a\n")
        assert struct.unpack(">II", image_bytes[16:24]) == (512, 512)


@pytest.mark.anyio
async def test_seed_demo_creates_repeatable_synthetic_cases_and_images(tmp_path: Path) -> None:
    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'seed.db').as_posix()}",
        demo_clinician_password="Clinician!Sample2026",
        demo_staff_password="Staff!Sample2026",
    )
    engine = create_async_engine(settings.database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    await seed_demo(settings, session_factory=factory)
    await seed_demo(settings, session_factory=factory)

    async with factory() as session:
        organization = await session.scalar(
            select(Organization).where(Organization.slug == settings.demo_org_slug)
        )
        assert organization is not None
        users = await session.scalar(
            select(func.count(User.id)).where(User.org_id == organization.id)
        )
        patients = await session.scalars(select(Patient).where(Patient.org_id == organization.id))
        cases = await session.scalars(select(Case).where(Case.org_id == organization.id))
        predictions = await session.scalar(
            select(func.count(Prediction.id)).where(Prediction.org_id == organization.id)
        )
        audit_events = await session.scalar(
            select(func.count(AuditEvent.id)).where(AuditEvent.org_id == organization.id)
        )
        patient_rows = list(patients.all())
        case_rows = list(cases.all())

    assert users == 2
    assert len(patient_rows) == 2
    assert {patient.display_label for patient in patient_rows} == {
        "SYN-DEMO-001",
        "SYN-DEMO-002",
    }
    assert len(case_rows) == 2
    assert all(case.status == "draft" for case in case_rows)
    assert all(
        case.clinical_notes and "not patient data" in case.clinical_notes for case in case_rows
    )
    assert predictions == 0
    assert audit_events == 4

    _assert_sample_images()

    await engine.dispose()
