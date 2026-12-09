"""Case persistence, clinic isolation, review authorization, and audit coverage."""

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from app.core.config import Settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_session
from app.main import create_app
from app.ml.adapters.raster import SanitizedImage
from app.ml.base import ModelVersion, PredictionResult
from app.models.auth import (
    ClinicReviewAdmin,
    ClinicVisibilityChange,
    Organization,
    SpecialtyAssignment,
    User,
)
from app.models.cases import AuditEvent, Case, CaseImage, Patient, Prediction, Review
from app.schemas.billing import DemoAccessPlan
from app.services import cases as case_service
from app.services import images as image_service
from app.services import inference as inference_service
from app.services.predictions import run_next_prediction
from app.storage.s3 import StorageUnavailableError
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

_CLINICIAN_PASSWORD = "Clinician!Sample2026"
_STAFF_PASSWORD = "Staff!Sample2026"


def test_photo_upload_saves_visit_and_queues_only_valid_clinic_images(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, settings, factory = _make_client(tmp_path / "photo.db")
    path = "/api/v1/demo/cases/photo"
    assert client.post(path).status_code == 401
    headers = {
        "Authorization": f"Bearer {_login(client, settings.demo_staff_email, _STAFF_PASSWORD)}"
    }
    patient = client.post(
        "/api/v1/patients", headers=headers, json={"display_label": "SYN-UPLOAD"}
    ).json()
    with factory.begin() as session:
        other_org = Organization(name="Synthetic other clinic", slug="other-upload")
        session.add(other_org)
        session.flush()
        other_patient = Patient(org_id=other_org.id, display_label="SYN-OTHER-UPLOAD")
        session.add(other_patient)
        session.flush()
        other_patient_id = str(other_patient.id)

    uploads: list[SanitizedImage] = []

    async def capture(image: SanitizedImage, *, settings: Settings) -> None:
        assert settings.app_env == "test"
        uploads.append(image)

    monkeypatch.setattr(image_service, "put_prepared_image", capture)
    photo = (
        Path(__file__).resolve().parents[2] / "docs/demo/images/synthetic-lesion-example-02.png"
    ).read_bytes()
    submission = {
        "patient_id": patient["id"],
        "submission_id": "ed9c8f78-94ae-4a84-beea-27cc6bde2924",
        "visit": {
            "visit_date": "2026-01-08",
            "examining_doctor": " Dr. Example ",
            "summary": " Fictional visit summary. ",
            "prescription": " Demo prescription.\nSecond line. ",
        },
    }

    def upload(body: dict[str, object], content: bytes = photo):
        return client.post(
            path,
            headers=headers,
            data={"submission": json.dumps(body)},
            files={"photo": ("fixture.png", content, "image/png")},
        )

    assert upload({**submission, "patient_id": other_patient_id}).status_code == 404
    assert upload({**submission, "visit": {"visit_date": "2026-02-30"}}).status_code == 422
    for field, limit in (("summary", 1000), ("prescription", 1500)):
        invalid_text = "Fictional note " + "x" * limit
        invalid = upload({**submission, "visit": {field: invalid_text}})
        assert invalid.status_code == 422
        assert "Fictional note" not in invalid.text
    assert upload(submission, b"invalid PNG").status_code == 415
    assert not uploads

    created = upload(submission)
    assert created.status_code == 201
    assert upload(submission).json() == created.json()
    changed_visit = {**submission["visit"], "prescription": "Different fictional entry."}
    assert upload({**submission, "visit": changed_visit}).status_code == 409
    assert len(uploads) == 1
    detail = client.get(f"/api/v1/cases/{created.json()['id']}", headers=headers).json()
    assert detail["metadata"]["visit"] == {
        "visit_date": "2026-01-08",
        "examining_doctor": "Dr. Example",
        "summary": "Fictional visit summary.",
        "prescription": "Demo prescription.\nSecond line.",
    }
    assert detail["predictions"][0]["status"] == "queued"
    assert detail["images"][0]["sha256"] == uploads[0].sha256

    monkeypatch.setattr(case_service, "demo_photo_max_bytes", lambda _specialty, _settings: 64)
    assert upload(submission, b"a" * (17 * 1024)).status_code == 413
    assert len(uploads) == 1


def test_assigned_doctor_updates_saved_visit_notes_staff_can_read(tmp_path: Path) -> None:
    client, settings, factory = _make_client(tmp_path / "visit-notes.db", access_plan="free")
    staff = {
        "Authorization": f"Bearer {_login(client, settings.demo_staff_email, _STAFF_PASSWORD)}"
    }
    doctor_token = _login(client, settings.demo_clinician_email, _CLINICIAN_PASSWORD)
    doctor = {"Authorization": f"Bearer {doctor_token}"}
    patients = "/api/v1/demo/patients"
    patient = client.post(
        patients,
        headers=doctor,
        json={"submission_id": str(uuid4()), "display_name": "Fictional Notes Patient"},
    ).json()
    submission = {
        "submission_id": str(uuid4()),
        "patient_id": patient["id"],
        "visit": {"visit_date": "2026-02-10", "examining_doctor": "Dr. Example"},
    }
    intake = "/api/v1/demo/specialties/skin/cases"
    saved = client.post(intake, headers=doctor, json=submission)
    assert saved.status_code == 201
    case_id = saved.json()["id"]
    case = f"/api/v1/cases/{case_id}"
    path = f"{case}/visit-notes"
    notes = {"summary": "Fictional initial summary.", "prescription": "Fictional prescription."}
    change = {"previous": {}, "notes": notes}
    assert client.put(path, json=change).status_code == 401
    assert client.put(path, headers=staff, json=change).status_code == 403
    assert (
        client.post(f"{case}/review", headers=staff, json={"decision": "accept"}).status_code == 403
    )

    detail = client.get(case, headers=staff)
    assert detail.status_code == 200
    assert detail.json()["can_review"] is False
    assert detail.json()["can_edit_visit_notes"] is False
    assert client.get(case, headers=doctor).json()["can_edit_visit_notes"] is True
    assert (
        client.put(
            path, headers=doctor, json={**change, "notes": {"summary": "x" * 1001}}
        ).status_code
        == 422
    )

    updated = client.put(path, headers=doctor, json=change)
    assert updated.status_code == 200
    assert updated.json() == notes
    assert client.put(path, headers=doctor, json=change).json() == notes
    detail = client.get(case, headers=staff).json()
    assert detail["metadata"]["visit"] == {**submission["visit"], **notes}
    assert detail["status"] == "draft"
    assert detail["review"] is None
    assert client.post(intake, headers=doctor, json=submission).json() == saved.json()
    changed_intake = {**submission, "visit": {**submission["visit"], **notes}}
    assert client.post(intake, headers=doctor, json=changed_intake).status_code == 409

    review = client.post(f"{case}/review", headers=doctor, json={"decision": "accept"})
    assert review.status_code == 201
    recorded_review = client.get(case, headers=staff).json()["review"]
    assert recorded_review["id"] == review.json()["id"]
    revised_notes = {"summary": "Fictional revised summary.", "prescription": None}
    stale = client.put(path, headers=doctor, json={"previous": {}, "notes": revised_notes})
    assert stale.status_code == 409
    assert stale.json()["type"] == "urn:dermaguard:visit-notes-conflict"
    assert (
        client.put(path, headers=doctor, json={"previous": notes, "notes": revised_notes}).json()
        == revised_notes
    )
    final = client.get(case, headers=staff).json()
    assert final["review"] == recorded_review
    assert final["status"] == "reviewed"
    assert final["metadata"]["visit"] == {
        **submission["visit"],
        "summary": revised_notes["summary"],
    }
    history = client.get(f"{patients}/{patient['id']}/timeline", headers=staff).json()
    assert history["visits"][0]["visit"] == {**submission["visit"], **revised_notes}

    with factory() as session:
        edits = session.scalars(
            select(AuditEvent).where(
                AuditEvent.action == "case.visit_notes.update",
                AuditEvent.entity_id == UUID(case_id),
            )
        ).all()
        assert len(edits) == 2
        assert {str(event.actor_id) for event in edits} == {str(final["created_by"])}


def test_only_main_clinic_account_can_archive_cases_and_preserve_history(tmp_path: Path) -> None:
    client, settings, factory = _make_client(tmp_path / "case-archive.db", access_plan="free")
    with factory.begin() as session:
        clinic = session.query(Organization).filter_by(slug=settings.demo_org_slug).one()
        other_clinic = Organization(name="Other synthetic clinic", slug="other-archive-clinic")
        session.add(other_clinic)
        session.flush()
        admin = User(
            org_id=clinic.id,
            email=settings.demo_clinic_admin_email,
            password_hash=hash_password(_STAFF_PASSWORD),
            role="staff",
            is_active=True,
        )
        other_admin = User(
            org_id=other_clinic.id,
            email="other-admin@demo.dermaguard.local",
            password_hash=hash_password(_STAFF_PASSWORD),
            role="staff",
            is_active=True,
        )
        session.add_all([admin, other_admin])
        session.flush()
        session.add(ClinicReviewAdmin(org_id=clinic.id, user_id=admin.id))
        session.add(ClinicReviewAdmin(org_id=other_clinic.id, user_id=other_admin.id))

    def headers(account: TestClient, email: str, password: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {_login(account, email, password)}"}

    staff = headers(client, settings.demo_staff_email, _STAFF_PASSWORD)
    doctor = headers(client, settings.demo_clinician_email, _CLINICIAN_PASSWORD)
    main = headers(client, admin.email, _STAFF_PASSWORD)
    other_app = create_app(settings.model_copy(update={"demo_org_slug": other_clinic.slug}))
    other_app.dependency_overrides[get_session] = client.app.dependency_overrides[get_session]
    foreign = headers(TestClient(other_app), other_admin.email, _STAFF_PASSWORD)
    patient = client.post(
        "/api/v1/demo/patients",
        headers=staff,
        json={"display_name": "Fictional Archive Patient", "submission_id": str(uuid4())},
    ).json()
    visit = {"visit_date": "2026-01-08", "summary": "Fictional archive test visit."}
    saved = client.post(
        "/api/v1/demo/specialties/skin/cases",
        headers=staff,
        json={"patient_id": patient["id"], "submission_id": str(uuid4()), "visit": visit},
    )
    assert saved.status_code == 201
    case_id = saved.json()["id"]
    path = f"/api/v1/cases/{case_id}"

    assert client.delete(path).status_code == 401
    assert client.delete(path, headers=staff).status_code == 403
    assert client.delete(path, headers=doctor).status_code == 403
    assert client.delete(path, headers=foreign).status_code == 404
    assert client.delete("/api/v1/cases/invalid", headers=main).status_code == 422
    with factory.begin() as session:
        case = session.get(Case, UUID(case_id))
        assert case is not None
        case.status = "processing"
    pending = client.delete(path, headers=main)
    assert pending.status_code == 409
    assert pending.json()["type"] == "urn:dermaguard:case-processing"
    with factory.begin() as session:
        case = session.get(Case, UUID(case_id))
        assert case is not None
        assert case.status == "processing"
        case.status = "draft"

    review = client.post(f"{path}/review", headers=doctor, json={"decision": "accept"})
    assert review.status_code == 201
    saved_review = client.get(path, headers=staff).json()["review"]
    assert saved_review["id"] == review.json()["id"]
    assert client.delete(path, headers=main).status_code == 204
    assert client.delete(path, headers=main).status_code == 204
    detail = client.get(path, headers=staff).json()
    assert detail["status"] == "archived"
    assert detail["review"] == saved_review
    assert detail["metadata"]["visit"] == visit
    archived_for_doctor = client.get(path, headers=doctor).json()
    assert archived_for_doctor["can_edit_visit_notes"] is False
    assert archived_for_doctor["can_review"] is False
    history = client.get("/api/v1/demo/cases/history?specialty=skin", headers=staff).json()
    assert history[0]["id"] == case_id and history[0]["status"] == "archived"
    timeline = client.get(f"/api/v1/demo/patients/{patient['id']}/timeline", headers=staff).json()
    assert timeline["visits"][0]["id"] == case_id
    assert timeline["visits"][0]["status"] == "archived"

    with factory() as session:
        event = session.scalars(
            select(AuditEvent).where(
                AuditEvent.org_id == clinic.id,
                AuditEvent.entity_id == UUID(case_id),
                AuditEvent.action == "case.archive",
            )
        ).one()
        assert event.actor_id == admin.id
        assert event.entity_type == "case"
        assert event.request_id


@pytest.mark.parametrize(
    "access_plan, expected_status", [("paid_demo", "processing"), ("free", "draft")]
)
def test_mri_intake_uses_specialty_and_entitlement(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    access_plan: DemoAccessPlan,
    expected_status: str,
) -> None:
    client, settings, factory = _make_client(
        tmp_path / "mri.db", access_plan=access_plan, mri_enabled=True
    )
    token = _login(client, settings.demo_staff_email, _STAFF_PASSWORD)
    headers = {"Authorization": f"Bearer {token}"}
    options_url = "/api/v1/demo/cases/options?specialty=brain_mri"
    options = client.get(options_url, headers=headers).json()
    assert options["image_mime_types"] == ["image/jpeg", "image/png"]
    assert options["model_predictions_enabled"] == (access_plan == "paid_demo")
    assert not options["image_required"]
    assert options["sample_ids"] == []
    assert options["metadata_schema"]["properties"]["sex"]["enum"] == ["male", "female"]
    patient = client.post(
        "/api/v1/demo/specialties/brain_mri/patients",
        headers=headers,
        json={"submission_id": str(uuid4()), "display_name": "Fictional MRI Example"},
    ).json()

    with factory.begin() as session:
        other_org = Organization(name="Other MRI clinic", slug="other-mri")
        session.add(other_org)
        session.flush()
        other_patient = Patient(
            org_id=other_org.id, display_label="SYN-OTHER-MRI", module_code="brain_mri"
        )
        session.add(other_patient)
        session.flush()
        other_patient_id = str(other_patient.id)

    async def capture(image: SanitizedImage, *, settings: Settings) -> None:
        assert image.mime == "image/png"

    monkeypatch.setattr(image_service, "put_prepared_image", capture)
    png = (
        Path(__file__).resolve().parents[2] / "docs/demo/images/synthetic-lesion-example-02.png"
    ).read_bytes()
    body = {
        "submission_id": str(uuid4()),
        "patient_id": patient["id"],
        "metadata": {"age": 30, "sex": "female"},
    }
    path = "/api/v1/demo/cases/photo?specialty=brain_mri"

    def upload(submission: dict[str, object], contents: bytes, url: str = path):
        return client.post(
            url,
            headers=headers,
            data={"submission": json.dumps(submission)},
            files={"photo": ("slice.png", contents, "image/png")},
        )

    assert client.post(path).status_code == 401
    assert upload({**body, "patient_id": other_patient_id}, png).status_code == 404
    for value in ("other", "unknown"):
        assert upload({**body, "metadata": {"sex": value}}, png).status_code == 422
    assert upload(body, b"invalid slice").status_code == 415
    assert upload(body, png, "/api/v1/demo/cases/photo?specialty=dental").status_code == 404
    case = upload(body, png)
    assert case.status_code == 201
    assert case.json()["module_code"] == "brain_mri"
    assert case.json()["status"] == expected_status
    detail = client.get(f"/api/v1/cases/{case.json()['id']}", headers=headers).json()
    assert detail["metadata"] == body["metadata"]
    assert len(detail["images"]) == 1
    assert len(detail["predictions"]) == (1 if access_plan == "paid_demo" else 0)
    record = client.post(
        "/api/v1/demo/specialties/brain_mri/cases",
        headers=headers,
        json={**body, "submission_id": str(uuid4())},
    )
    assert record.status_code == 201
    assert record.json()["status"] == "draft"


def _make_client(
    database_path: Path,
    *,
    access_plan: DemoAccessPlan = "paid_demo",
    free_photo_limit: int = 3,
    mri_enabled: bool = False,
) -> tuple[TestClient, Settings, sessionmaker[Session]]:
    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{database_path.as_posix()}",
        demo_clinician_password=_CLINICIAN_PASSWORD,
        demo_staff_password=_STAFF_PASSWORD,
        demo_access_plan=access_plan,
        demo_free_photo_limit=free_photo_limit,
        demo_mri_enabled=mri_enabled,
    )
    sync_engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    Base.metadata.create_all(sync_engine)
    sync_factory = sessionmaker(sync_engine, expire_on_commit=False)
    with sync_factory.begin() as session:
        organization = Organization(name=settings.demo_org_name, slug=settings.demo_org_slug)
        session.add(organization)
        session.flush()
        session.add_all(
            [
                User(
                    org_id=organization.id,
                    email=settings.demo_clinician_email,
                    password_hash=hash_password(_CLINICIAN_PASSWORD),
                    role="clinician",
                    is_active=True,
                ),
                User(
                    org_id=organization.id,
                    email=settings.demo_staff_email,
                    password_hash=hash_password(_STAFF_PASSWORD),
                    role="staff",
                    is_active=True,
                ),
            ]
        )
        session.flush()
        clinician = session.query(User).filter_by(email=settings.demo_clinician_email).one()
        staff = session.query(User).filter_by(email=settings.demo_staff_email).one()
        session.add(
            SpecialtyAssignment(
                org_id=organization.id,
                doctor_id=clinician.id,
                specialty="skin",
                assigned_by=staff.id,
            )
        )

    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    app = create_app(settings)

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    return TestClient(app), settings, sync_factory


def _login(client: TestClient, email: str, password: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return str(response.json()["access_token"])


def test_public_pricing_catalog_lists_scan_bundles_and_features() -> None:
    client = TestClient(create_app(Settings(app_env="test")))

    response = client.get("/api/v1/billing/plans")

    assert response.status_code == 200
    assert response.json() == {
        "plans": [
            {
                "code": "single",
                "scans": 1,
                "price_piastres": 3_500,
                "users": None,
                "storage_gb": None,
            },
            {"code": "starter", "scans": 25, "price_piastres": 82_500, "users": 3, "storage_gb": 5},
            {
                "code": "growth",
                "scans": 50,
                "price_piastres": 155_000,
                "users": 15,
                "storage_gb": 50,
            },
            {
                "code": "pro",
                "scans": 150,
                "price_piastres": 435_000,
                "users": 60,
                "storage_gb": 250,
            },
            {
                "code": "max",
                "scans": 300,
                "price_piastres": 810_000,
                "users": None,
                "storage_gb": None,
            },
        ],
    }


def test_free_clinic_saves_photos_without_predictions_until_the_configured_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, settings, factory = _make_client(
        tmp_path / "free-access.db", access_plan="free", free_photo_limit=3
    )
    headers = {
        "Authorization": f"Bearer {_login(client, settings.demo_staff_email, _STAFF_PASSWORD)}"
    }
    assert client.get("/api/v1/billing/status").status_code == 401

    patient = client.post(
        "/api/v1/patients", headers=headers, json={"display_label": "SYN-FREE"}
    ).json()
    path = "/api/v1/demo/cases"
    body = {"patient_id": patient["id"], "sample_id": "01"}
    uploads: list[SanitizedImage] = []

    async def save_image(image: SanitizedImage, *, settings: Settings) -> None:
        uploads.append(image)

    async def fail_upload(image: SanitizedImage, *, settings: Settings) -> None:
        raise StorageUnavailableError("synthetic test failure")

    retry = {**body, "submission_id": str(uuid4())}
    monkeypatch.setattr(image_service, "put_prepared_image", fail_upload)
    assert client.post(path, headers=headers, json=retry).status_code == 503
    assert client.get("/api/v1/billing/status", headers=headers).json()["photos_used"] == 0
    monkeypatch.setattr(image_service, "put_prepared_image", save_image)
    saved = client.post(path, headers=headers, json=retry)
    assert saved.status_code == 201
    assert saved.json()["status"] == "draft"
    detail = client.get(f"/api/v1/cases/{saved.json()['id']}", headers=headers).json()
    assert detail["model_predictions_enabled"] is False
    assert len(detail["images"]) == 1
    assert detail["predictions"] == []

    assert (
        client.post(path, headers=headers, json={**body, "submission_id": str(uuid4())}).status_code
        == 201
    )
    photo = (
        Path(__file__).resolve().parents[2] / "docs/demo/images/synthetic-lesion-example-02.png"
    ).read_bytes()
    upload_data = {
        "submission": json.dumps({"patient_id": patient["id"], "submission_id": str(uuid4())})
    }
    files = {"photo": ("sample.png", photo, "image/png")}
    assert (
        client.post(f"{path}/photo", headers=headers, data=upload_data, files=files).status_code
        == 201
    )
    assert len(uploads) == 3
    assert client.post(path, headers=headers, json=retry).json() == saved.json()
    limit = client.post(path, headers=headers, json={**body, "submission_id": str(uuid4())})
    assert limit.status_code == 409
    assert limit.json()["type"] == "urn:dermaguard:photo-limit"
    assert len(uploads) == 3
    options = client.get(f"{path}/options", headers=headers).json()
    assert options["photo_slots_remaining"] == 0
    assert options["model_predictions_enabled"] is False
    note_only = client.post(
        "/api/v1/demo/specialties/skin/cases",
        headers=headers,
        json={"patient_id": patient["id"], "submission_id": str(uuid4())},
    )
    assert note_only.status_code == 201
    assert client.get("/api/v1/billing/status", headers=headers).json() == {
        "access_plan": "free",
        "model_predictions": False,
        "photo_limit": 3,
        "photos_used": 3,
    }
    with factory() as session:
        assert session.query(CaseImage).count() == 3
        assert session.query(Prediction).count() == 0


def test_worker_results_are_tenant_scoped_and_review_is_separate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, settings, factory = _make_client(tmp_path / "results.db")
    calls: list[str] = []

    async def capture_upload(image: SanitizedImage, *, settings: Settings) -> None:
        pass

    async def predict(
        module_code: str, *, image: CaseImage, metadata: dict[str, object], settings: Settings
    ) -> PredictionResult:
        assert metadata == {"age": 37}
        calls.append(module_code)
        return PredictionResult(
            probabilities={
                "disease.benign": 0.1,
                "disease.malignant": 0.9,
                "lesion_type.mel": 0.5,
                "lesion_type.nv": 0.5,
            },
            top3=[{"stage": "lesion_type", "class": "mel", "probability": 0.5}],
            model_versions={
                "disease": ModelVersion("disease-demo", "a" * 64),
                "lesion_type": ModelVersion("type-demo", "b" * 64),
            },
            needs_specialist=True,
            high_risk_alert=True,
            input_sha256="c" * 64,
            inference_ms=6,
        )

    async def sign_image(image: CaseImage, *, settings: Settings) -> str:
        return "http://127.0.0.1:9000/synthetic"

    monkeypatch.setattr(image_service, "put_prepared_image", capture_upload)
    monkeypatch.setattr(image_service, "sign_case_image", sign_image, raising=False)
    monkeypatch.setattr(inference_service, "predict_stored_image", predict, raising=False)
    staff = {
        "Authorization": f"Bearer {_login(client, settings.demo_staff_email, _STAFF_PASSWORD)}"
    }
    clinician_token = _login(client, settings.demo_clinician_email, _CLINICIAN_PASSWORD)
    clinician = {"Authorization": f"Bearer {clinician_token}"}
    patient = client.post(
        "/api/v1/patients", headers=staff, json={"display_label": "SYN-RESULT-01"}
    ).json()
    record = client.post(
        "/api/v1/demo/cases",
        headers=staff,
        json={
            "submission_id": "8259207e-2553-4dbf-b5b0-2fa08bf988e6",
            "patient_id": patient["id"],
            "sample_id": "01",
            "metadata": {"age": 37},
            "visit": {"summary": "Fictional visit summary.", "prescription": "Demo entry."},
        },
    ).json()
    route = f"/api/v1/cases/{record['id']}"

    with factory.begin() as session:
        case = session.get(Case, UUID(record["id"]))
        assert case is not None
        own_org_id = case.org_id
        other_org = Organization(name="Synthetic second clinic", slug="second-result")
        session.add(other_org)
        session.flush()
        other_org_id = other_org.id
        other_patient = Patient(org_id=other_org_id, display_label="SYN-FOREIGN-01")
        other_user = User(
            org_id=other_org_id,
            email="staff@foreign.demo",
            password_hash=hash_password(_STAFF_PASSWORD),
            role="staff",
        )
        session.add_all([other_patient, other_user])
        session.flush()
        other_case = Case(
            org_id=other_org_id,
            patient_id=other_patient.id,
            created_by=other_user.id,
            module_code="skin",
        )
        session.add(other_case)
        session.flush()
        foreign_image = CaseImage(
            org_id=other_org_id,
            case_id=other_case.id,
            storage_key="synthetic",
            size_bytes=4,
            mime="image/png",
        )
        session.add(foreign_image)
        session.flush()
        foreign_image_id = foreign_image.id

    async def process(*, interrupted: bool = False) -> None:
        engine = create_async_engine(settings.database_url, poolclass=NullPool)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with factory() as session:
                assert not await run_next_prediction(
                    session, org_id=other_org_id, settings=settings
                )
                if interrupted:
                    with pytest.raises(asyncio.CancelledError):
                        await run_next_prediction(session, org_id=own_org_id, settings=settings)
                    return
                assert await run_next_prediction(session, org_id=own_org_id, settings=settings)
                assert not await run_next_prediction(session, org_id=own_org_id, settings=settings)
        finally:
            await engine.dispose()

    async def interrupt(*args: object, **kwargs: object) -> PredictionResult:
        raise asyncio.CancelledError

    with monkeypatch.context() as interrupted_worker:
        interrupted_worker.setattr(inference_service, "predict_stored_image", interrupt)
        asyncio.run(process(interrupted=True))
    assert client.get(route, headers=staff).json()["predictions"][0]["status"] == "queued"

    asyncio.run(process())
    assert calls == ["skin"]
    result = client.get(route, headers=staff).json()
    assert result["status"] == "awaiting_review"
    prediction = result["predictions"][0]
    assert prediction["status"] == "completed"
    assert prediction["needs_specialist"] is True
    assert prediction["details"]["stages"] == ["disease", "lesion_type"]
    assert prediction["details"]["model_versions"]["disease"]["version"] == "disease-demo"
    assert prediction["details"]["model_versions"]["lesion_type"]["sha256"] == "b" * 64
    assert prediction["details"]["high_risk_alert"] is True
    image_route = f"{route}/images/{result['images'][0]['id']}/url"
    assert client.get(image_route).status_code == 401
    assert client.get(image_route, headers=staff).json() == {
        "url": "http://127.0.0.1:9000/synthetic",
        "expires_in": 60,
    }
    assert client.get(f"{route}/images/{foreign_image_id}/url", headers=staff).status_code == 404

    review = {
        "prediction_id": prediction["id"],
        "decision": "inconclusive",
        "comments": "Synthetic review.",
    }
    assert client.post(f"{route}/review", headers=staff, json=review).status_code == 403
    assert client.post(f"{route}/review", headers=clinician, json=review).status_code == 201
    assert client.post(f"{route}/review", headers=clinician, json=review).status_code == 409
    reviewed = client.get(route, headers=staff).json()
    assert reviewed["status"] == "reviewed"
    assert reviewed["review"]["decision"] == "inconclusive"
    assert reviewed["predictions"][0] == prediction

    async def unavailable(*args: object, **kwargs: object) -> PredictionResult:
        raise StorageUnavailableError("Private image storage is unavailable.")

    monkeypatch.setattr(inference_service, "predict_stored_image", unavailable)
    failed_case = client.post(
        "/api/v1/demo/cases",
        headers=staff,
        json={
            "submission_id": "38eaa699-46fb-4713-933a-c997ca502416",
            "patient_id": patient["id"],
            "sample_id": "02",
        },
    ).json()
    asyncio.run(process())
    failed = client.get(f"/api/v1/cases/{failed_case['id']}", headers=staff).json()
    assert failed["status"] == "draft"
    assert failed["predictions"][0]["status"] == "failed"
    assert failed["predictions"][0]["details"] is None


def test_demo_intake_queues_a_private_sample_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, settings, factory = _make_client(tmp_path / "intake.db")
    uploads: list[SanitizedImage] = []

    async def capture_upload(image: SanitizedImage, *, settings: Settings) -> None:
        assert settings.app_env == "test"
        uploads.append(image)

    monkeypatch.setattr(image_service, "put_prepared_image", capture_upload, raising=False)
    assert client.get("/api/v1/demo/cases/options").status_code == 401
    assert client.post("/api/v1/demo/cases", json={}).status_code == 401
    token = _login(client, settings.demo_staff_email, _STAFF_PASSWORD)
    headers = {"Authorization": f"Bearer {token}"}
    patient = client.post(
        "/api/v1/patients", headers=headers, json={"display_label": "SYN-INTAKE-01"}
    ).json()
    with factory.begin() as session:
        other_org = Organization(name="Synthetic other clinic", slug="other-intake")
        session.add(other_org)
        session.flush()
        other_patient = Patient(org_id=other_org.id, display_label="SYN-OTHER-01")
        session.add(other_patient)
        session.flush()
        other_patient_id = str(other_patient.id)

    options = client.get("/api/v1/demo/cases/options", headers=headers)
    assert options.status_code == 200
    assert options.json()["patients"] == [patient]
    assert options.json()["sample_ids"] == ["01", "02"]
    fields = options.json()["metadata_schema"]["properties"]
    assert set(fields) == {"age", "sex", "lesion_size_mm"}
    assert fields["sex"]["enum"] == ["male", "female"]
    payload = {
        "submission_id": "a5b49570-b74d-4522-9715-ea704ffd5c1e",
        "patient_id": patient["id"],
        "sample_id": "01",
        "metadata": {"age": 37, "sex": "male"},
    }
    assert (
        client.post(
            "/api/v1/demo/cases", headers=headers, json={**payload, "patient_id": other_patient_id}
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/demo/cases", headers=headers, json={**payload, "sample_id": "03"}
        ).status_code
        == 422
    )
    for metadata in (
        {"age": 121},
        {"age": True},
        {"symptoms": "synthetic"},
        {"sex": "other"},
        {"sex": "unknown"},
    ):
        assert (
            client.post(
                "/api/v1/demo/cases", headers=headers, json={**payload, "metadata": metadata}
            ).status_code
            == 422
        )
    assert not uploads

    created = client.post("/api/v1/demo/cases", headers=headers, json=payload)
    assert created.status_code == 201
    record = created.json()
    assert record["status"] == "processing"
    retry = client.post("/api/v1/demo/cases", headers=headers, json=payload)
    assert retry.status_code == 201
    assert retry.json() == record
    assert (
        client.post(
            "/api/v1/demo/cases", headers=headers, json={**payload, "sample_id": "02"}
        ).status_code
        == 409
    )
    assert len(uploads) == 1
    assert uploads[0].mime == "image/png"

    assert client.get("/api/v1/cases", headers=headers).json() == [record]
    detail = client.get(f"/api/v1/cases/{record['id']}", headers=headers).json()
    assert detail["metadata"] == payload["metadata"]
    assert detail["images"][0]["sha256"] == uploads[0].sha256
    assert "storage_key" not in detail["images"][0]
    assert detail["predictions"][0]["status"] == "queued"

    with factory() as session:
        (image,) = session.scalars(select(CaseImage)).all()
        (prediction,) = session.scalars(select(Prediction)).all()
        assert image.storage_key == uploads[0].storage_key
        assert prediction.image_id == image.id
        assert (
            len(session.scalars(select(AuditEvent).where(AuditEvent.action == "case.create")).all())
            == 1
        )


def test_demo_intake_rolls_back_when_storage_is_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, settings, factory = _make_client(tmp_path / "intake-unavailable.db")

    async def unavailable(image: SanitizedImage, *, settings: Settings) -> None:
        raise StorageUnavailableError("Private image storage is unavailable.")

    monkeypatch.setattr(image_service, "put_prepared_image", unavailable, raising=False)
    token = _login(client, settings.demo_clinician_email, _CLINICIAN_PASSWORD)
    headers = {"Authorization": f"Bearer {token}"}
    patient = client.post(
        "/api/v1/patients", headers=headers, json={"display_label": "SYN-INTAKE-02"}
    ).json()
    response = client.post(
        "/api/v1/demo/cases",
        headers=headers,
        json={
            "submission_id": "898a92c5-a9ea-4b8e-9fee-a225aac2f2aa",
            "patient_id": patient["id"],
            "sample_id": "02",
        },
    )
    assert response.status_code == 503
    assert client.get("/api/v1/cases", headers=headers).json() == []
    with factory() as session:
        assert session.scalars(select(CaseImage)).all() == []
        assert session.scalars(select(Prediction)).all() == []


def test_cases_persist_review_is_separate_and_actions_are_audited(tmp_path: Path) -> None:
    client, settings, factory = _make_client(tmp_path / "records.db")
    staff_token = _login(client, settings.demo_staff_email, _STAFF_PASSWORD)
    clinician_token = _login(client, settings.demo_clinician_email, _CLINICIAN_PASSWORD)

    patient_response = client.post(
        "/api/v1/patients",
        json={"display_label": "SYN-CASE-001"},
        headers={"Authorization": f"Bearer {staff_token}"},
    )
    assert patient_response.status_code == 201
    patient_id = patient_response.json()["id"]

    case_response = client.post(
        "/api/v1/cases",
        json={
            "patient_id": patient_id,
            "module_code": "skin",
            "metadata": {"body_site": "arm", "symptoms": ["synthetic"]},
            "clinical_notes": "Fictional note for testing.",
        },
        headers={"Authorization": f"Bearer {staff_token}"},
    )
    assert case_response.status_code == 201
    case_id = UUID(case_response.json()["id"])
    assert case_response.json()["status"] == "draft"

    with factory.begin() as session:
        case = session.get(Case, case_id)
        assert case is not None
        image = CaseImage(
            org_id=case.org_id,
            case_id=case.id,
            storage_key="private/synthetic/case-001",
            sha256="a" * 64,
            width=512,
            height=512,
            size_bytes=4096,
            mime="image/jpeg",
        )
        prediction = Prediction(
            org_id=case.org_id,
            case_id=case.id,
            status="completed",
            model_version="synthetic-model-v1",
            probabilities={"class_a": 0.8, "class_b": 0.2},
            top3=[{"class": "class_a", "probability": 0.8}],
        )
        session.add_all([image, prediction])
        session.flush()
        prediction_id = prediction.id
        original_probabilities = dict(prediction.probabilities or {})

    staff_review = client.post(
        f"/api/v1/cases/{case_id}/review",
        json={"prediction_id": str(prediction_id), "decision": "confirm"},
        headers={"Authorization": f"Bearer {staff_token}"},
    )
    assert staff_review.status_code == 403

    detail_before = client.get(
        f"/api/v1/cases/{case_id}",
        headers={"Authorization": f"Bearer {clinician_token}"},
    )
    assert detail_before.status_code == 200
    assert detail_before.json()["predictions"][0]["probabilities"] == original_probabilities
    assert detail_before.json()["review"] is None
    assert detail_before.json()["images"][0]["sha256"] == "a" * 64
    assert "storage_key" not in detail_before.json()["images"][0]

    review_response = client.post(
        f"/api/v1/cases/{case_id}/review",
        json={
            "prediction_id": str(prediction_id),
            "decision": "override",
            "final_diagnosis": "synthetic alternative",
            "comments": "Fictional clinician note.",
        },
        headers={"Authorization": f"Bearer {clinician_token}"},
    )
    assert review_response.status_code == 201
    assert review_response.json()["decision"] == "override"

    detail_after = client.get(
        f"/api/v1/cases/{case_id}",
        headers={"Authorization": f"Bearer {clinician_token}"},
    )
    assert detail_after.status_code == 200
    assert detail_after.json()["status"] == "reviewed"
    assert detail_after.json()["review"]["final_diagnosis"] == "synthetic alternative"
    assert detail_after.json()["predictions"][0]["probabilities"] == original_probabilities

    duplicate = client.post(
        f"/api/v1/cases/{case_id}/review",
        json={"prediction_id": str(prediction_id), "decision": "inconclusive"},
        headers={"Authorization": f"Bearer {clinician_token}"},
    )
    assert duplicate.status_code == 409

    listed = client.get(
        "/api/v1/cases",
        headers={"Authorization": f"Bearer {staff_token}"},
    )
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [str(case_id)]

    with factory() as session:
        persisted_review = session.query(Review).filter_by(case_id=case_id).one()
        persisted_prediction = session.get(Prediction, prediction_id)
        assert persisted_prediction is not None
        assert persisted_prediction.probabilities == original_probabilities
        assert persisted_review.reviewer_id == UUID(detail_after.json()["review"]["reviewer_id"])
        organization = session.query(Organization).filter_by(slug=settings.demo_org_slug).one()
        audit_actions = {
            action
            for (action,) in session.query(AuditEvent.action).filter_by(org_id=organization.id)
        }
        assert audit_actions == {
            "patient.create",
            "case.create",
            "case.read",
            "patient.read",
            "review.submit",
            "case.list",
        }


def test_case_patient_and_detail_reads_are_clinic_scoped(tmp_path: Path) -> None:
    client, settings, factory = _make_client(tmp_path / "tenant.db")
    assert (
        client.post("/api/v1/patients", json={"display_label": "Unauthenticated"}).status_code
        == 401
    )
    assert client.get("/api/v1/cases").status_code == 401
    clinician_token = _login(client, settings.demo_clinician_email, _CLINICIAN_PASSWORD)
    headers = {"Authorization": f"Bearer {clinician_token}"}

    own_patient = client.post(
        "/api/v1/patients", json={"display_label": "SYN-OWN"}, headers=headers
    )
    own_case = client.post(
        "/api/v1/cases",
        json={"patient_id": own_patient.json()["id"], "module_code": "skin"},
        headers=headers,
    )
    assert own_case.status_code == 201

    with factory.begin() as session:
        other_org = Organization(name="Synthetic Other Clinic", slug="other-clinic")
        session.add(other_org)
        session.flush()
        other_user = User(
            org_id=other_org.id,
            email="other@demo.dermaguard.local",
            password_hash=hash_password("OtherStaff!Sample2026"),
            role="staff",
            is_active=True,
        )
        session.add(other_user)
        session.flush()
        other_patient = Patient(org_id=other_org.id, display_label="SYN-OTHER")
        session.add(other_patient)
        session.flush()
        other_case = Case(
            org_id=other_org.id,
            patient_id=other_patient.id,
            module_code="skin",
            created_by=other_user.id,
            status="draft",
            metadata_json={},
        )
        session.add(other_case)
        session.flush()
        other_patient_id = other_patient.id
        other_case_id = other_case.id

    denied_create = client.post(
        "/api/v1/cases",
        json={"patient_id": str(other_patient_id), "module_code": "skin"},
        headers=headers,
    )
    denied_read = client.get(f"/api/v1/cases/{other_case_id}", headers=headers)
    denied_review = client.post(
        f"/api/v1/cases/{own_case.json()['id']}/review",
        json={"prediction_id": str(UUID(int=0)), "decision": "confirm"},
    )
    invalid_override = client.post(
        f"/api/v1/cases/{own_case.json()['id']}/review",
        json={"prediction_id": str(UUID(int=0)), "decision": "override"},
        headers=headers,
    )
    assert denied_create.status_code == 404
    assert denied_read.status_code == 404
    assert denied_review.status_code == 401
    assert invalid_override.status_code == 422

    own_list = client.get("/api/v1/cases", headers=headers)
    assert [record["id"] for record in own_list.json()] == [own_case.json()["id"]]

    with factory() as session:
        own_org = session.query(Organization).filter_by(slug=settings.demo_org_slug).one()
        actions = {
            event.action
            for event in session.query(AuditEvent).filter(AuditEvent.org_id == own_org.id).all()
        }
        assert actions == {"patient.create", "patient.read", "case.create", "case.list"}


def test_demo_history_returns_only_own_case_status_and_synthetic_reference(tmp_path: Path) -> None:
    client, settings, factory = _make_client(tmp_path / "history.db")
    path = "/api/v1/demo/cases/history"
    assert client.get(path).status_code == 401
    headers = {
        "Authorization": f"Bearer {_login(client, settings.demo_staff_email, _STAFF_PASSWORD)}"
    }
    assert client.get(path, headers=headers).json() == []

    with factory.begin() as session:
        staff = session.query(User).filter_by(email=settings.demo_staff_email).one()
        other_org = Organization(name="Other synthetic clinic", slug="other-history")
        session.add(other_org)
        session.flush()
        other_staff = User(
            org_id=other_org.id,
            email="other-history@demo.dermaguard.local",
            password_hash=hash_password("OtherStaff!Sample2026"),
            role="staff",
            is_active=True,
        )
        patient = Patient(org_id=staff.org_id, display_label="SYN-HISTORY-001")
        other_patient = Patient(org_id=other_org.id, display_label=patient.display_label)
        session.add_all([patient, other_patient, other_staff])
        session.flush()
        first = Case(
            org_id=staff.org_id,
            patient_id=patient.id,
            created_by=staff.id,
            module_code="skin",
            status="awaiting_review",
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
        latest = Case(
            org_id=staff.org_id,
            patient_id=patient.id,
            created_by=staff.id,
            module_code="skin",
            status="reviewed",
            created_at=datetime(2026, 1, 2, tzinfo=UTC),
            clinical_notes="Synthetic private notes from the case detail.",
        )
        other = Case(
            org_id=other_org.id,
            patient_id=other_patient.id,
            created_by=other_staff.id,
            module_code="skin",
            status="processing",
        )
        session.add_all([first, latest, other])
        session.flush()
        own_org_id, patient_id = staff.org_id, patient.id
        first_id, latest_id = str(first.id), str(latest.id)

    response = client.get(path, headers=headers)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    entries = response.json()
    assert [(entry["id"], entry["status"]) for entry in entries] == [
        (latest_id, "reviewed"),
        (first_id, "awaiting_review"),
    ]
    assert {entry["patient_reference"] for entry in entries} == {"SYN-HISTORY-001"}
    assert entries[0]["patient_name"] == "SYN-HISTORY-001"
    assert set(entries[0]) == {"id", "patient_reference", "patient_name", "status", "created_at"}
    with factory() as session:
        events = session.scalars(select(AuditEvent).where(AuditEvent.org_id == own_org_id)).all()
        assert [event.entity_id for event in events if event.action == "patient.read"] == [
            patient_id
        ]
        assert sum(event.action == "case.list" for event in events) == 2


def test_only_same_clinic_admin_assigns_doctors_and_only_assigned_doctors_review(
    tmp_path: Path,
) -> None:
    client, settings, factory = _make_client(tmp_path / "review-access.db")
    with factory.begin() as session:
        clinic = session.query(Organization).filter_by(slug=settings.demo_org_slug).one()
        other_clinic = Organization(name="Other synthetic clinic", slug="foreign-review-clinic")
        session.add(other_clinic)
        session.flush()
        admin = User(
            org_id=clinic.id,
            email=settings.demo_clinic_admin_email,
            role="staff",
            password_hash=hash_password(_STAFF_PASSWORD),
            is_active=True,
        )
        doctor = User(
            org_id=clinic.id,
            email=settings.demo_second_clinician_email,
            role="clinician",
            password_hash=hash_password(_CLINICIAN_PASSWORD),
            is_active=True,
        )
        foreign = User(
            org_id=other_clinic.id,
            email="foreign-doctor@demo.dermaguard.local",
            role="clinician",
            password_hash=hash_password(_CLINICIAN_PASSWORD),
            is_active=True,
        )
        session.add_all([admin, doctor, foreign])
        session.flush()
        session.add(ClinicReviewAdmin(org_id=clinic.id, user_id=admin.id))
        doctor_id, foreign_id, admin_id = doctor.id, foreign.id, admin.id

    def bearer(email: str, password: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {_login(client, email, password)}"}

    admin_headers = bearer(settings.demo_clinic_admin_email, _STAFF_PASSWORD)
    doctor_headers = bearer(settings.demo_second_clinician_email, _CLINICIAN_PASSWORD)
    other_doctor = bearer(settings.demo_clinician_email, _CLINICIAN_PASSWORD)
    foreign_app = create_app(settings.model_copy(update={"demo_org_slug": other_clinic.slug}))
    foreign_app.dependency_overrides[get_session] = client.app.dependency_overrides[get_session]
    foreign_token = _login(TestClient(foreign_app), foreign.email, _CLINICIAN_PASSWORD)
    foreign_headers = {"Authorization": f"Bearer {foreign_token}"}
    uri = "/api/v1/clinic/review-admin"
    assignment = f"{uri}/doctors/{doctor_id}/specialties/dental"
    assert client.get(f"{uri}/access").status_code == 401
    assert client.get(f"{uri}/doctors").status_code == 401
    assert client.put(assignment, json={"assigned": True}).status_code == 401
    assert client.get(f"{uri}/access", headers=admin_headers).json() == {"allowed": True}
    assert client.get(f"{uri}/access", headers=doctor_headers).json() == {"allowed": False}
    roster = client.get(f"{uri}/doctors", headers=admin_headers)
    assert roster.headers["cache-control"] == "private, no-store"
    assert {row["email"] for row in roster.json()} == {
        settings.demo_clinician_email,
        settings.demo_second_clinician_email,
    }
    assert client.get(f"{uri}/doctors", headers=doctor_headers).status_code == 403
    assert (
        client.put(assignment, headers=doctor_headers, json={"assigned": True}).status_code == 403
    )
    assert (
        client.put(
            f"{uri}/doctors/{foreign_id}/specialties/dental",
            headers=admin_headers,
            json={"assigned": True},
        ).status_code
        == 404
    )
    assert (
        client.put(
            f"{uri}/doctors/{admin_id}/specialties/dental",
            headers=admin_headers,
            json={"assigned": True},
        ).status_code
        == 404
    )
    assert (
        client.put(assignment, headers=admin_headers, json={"assigned": "true"}).status_code == 422
    )

    def new_case(specialty: str) -> str:
        base = f"/api/v1/demo/specialties/{specialty}"
        patient = client.post(
            f"{base}/patients",
            headers=admin_headers,
            json={"submission_id": str(uuid4()), "display_name": "Synthetic Review Patient"},
        )
        assert patient.status_code == 201
        result = client.post(
            f"{base}/cases",
            headers=admin_headers,
            json={"submission_id": str(uuid4()), "patient_id": patient.json()["id"]},
        )
        assert result.status_code == 201
        return f"/api/v1/cases/{result.json()['id']}"

    dental = new_case("dental")
    chest = new_case("chest")
    accept = {"decision": "accept"}
    decline = {"decision": "decline", "comments": "Synthetic decision"}
    notes_path = f"{dental}/visit-notes"
    notes = {"previous": {}, "notes": {"summary": "Fictional specialty notes."}}
    assert client.get(dental, headers=foreign_headers).status_code == 404
    assert client.put(notes_path, headers=foreign_headers, json=notes).status_code == 404
    assert client.put(notes_path, headers=doctor_headers, json=notes).status_code == 403
    assert client.get(dental, headers=doctor_headers).json()["can_review"] is False
    assert client.post(f"{dental}/review", headers=doctor_headers, json=accept).status_code == 403
    for _ in range(2):
        assert client.put(assignment, headers=admin_headers, json={"assigned": True}).json() == {
            "assigned": True
        }
    assert client.get(dental, headers=doctor_headers).json()["can_review"] is True
    assert client.get(dental, headers=doctor_headers).json()["can_edit_visit_notes"] is True
    assert client.put(notes_path, headers=other_doctor, json=notes).status_code == 403
    assert client.post(f"{dental}/review", headers=other_doctor, json=accept).status_code == 403
    assert client.post(f"{dental}/review", headers=admin_headers, json=accept).status_code == 403
    assert client.post(f"{chest}/review", headers=doctor_headers, json=accept).status_code == 403
    first_doctor_id = next(
        row["id"] for row in roster.json() if row["email"] == settings.demo_clinician_email
    )
    first_assignment = f"{uri}/doctors/{first_doctor_id}/specialties/dental"
    assert (
        client.put(first_assignment, headers=admin_headers, json={"assigned": True}).status_code
        == 200
    )
    assert client.get(dental, headers=other_doctor).json()["can_review"] is True
    assert client.get(dental, headers=doctor_headers).json()["can_review"] is True
    accepted = client.post(f"{dental}/review", headers=doctor_headers, json=accept)
    assert accepted.status_code == 201
    assert accepted.json()["decision"] == "accept"
    assert accepted.json()["prediction_id"] is None
    assert client.post(f"{dental}/review", headers=doctor_headers, json=decline).status_code == 409

    assert client.put(assignment, headers=admin_headers, json={"assigned": False}).json() == {
        "assigned": False
    }
    assert client.put(notes_path, headers=doctor_headers, json=notes).status_code == 403
    second_dental = new_case("dental")
    assert (
        client.post(f"{second_dental}/review", headers=doctor_headers, json=decline).status_code
        == 403
    )
    assert client.put(assignment, headers=admin_headers, json={"assigned": True}).status_code == 200
    declined = client.post(f"{second_dental}/review", headers=doctor_headers, json=decline)
    assert declined.status_code == 201
    assert (
        client.get(second_dental, headers=doctor_headers).json()["review"]["decision"] == "decline"
    )

    with factory() as session:
        history = (
            session.query(SpecialtyAssignment)
            .filter_by(doctor_id=doctor_id, specialty="dental")
            .all()
        )
        assert len(history) == 2
        assert {entry.revoked_by for entry in history} == {None, admin_id}
        assert all(entry.assigned_by == admin_id for entry in history)


def test_demo_specialties_share_patients_and_scope_case_views(tmp_path: Path) -> None:
    client, settings, factory = _make_client(tmp_path / "specialties.db")
    headers = {
        "Authorization": f"Bearer {_login(client, settings.demo_staff_email, _STAFF_PASSWORD)}"
    }
    dental = "/api/v1/demo/specialties/dental"
    brain = "/api/v1/demo/specialties/brain_mri"
    name = {"submission_id": str(uuid4()), "display_name": "  Noor Example  "}
    assert client.post(f"{dental}/patients", json=name).status_code == 401
    created = client.post(f"{dental}/patients", headers=headers, json=name)
    assert created.status_code == 201
    patient = created.json()
    assert patient["display_name"] == "Noor Example"
    assert client.post(f"{dental}/patients", headers=headers, json=name).json() == patient
    brain_patient = client.post(f"{brain}/patients", headers=headers, json=name).json()
    assert brain_patient["id"] != patient["id"]

    options_path = "/api/v1/demo/cases/options"
    options = client.get(options_path, params={"specialty": "dental"}, headers=headers).json()
    assert options["patients"] == [patient]
    assert options["sample_ids"] == []
    assert options["max_photo_bytes"] == 0
    assert client.get(options_path, headers=headers).json()["patients"] == []

    submission = {
        "submission_id": str(uuid4()),
        "patient_id": patient["id"],
        "visit": {
            "visit_date": "2026-01-08",
            "examining_doctor": "Dr. Example",
            "summary": "Fictional dental visit summary.",
            "prescription": "Fictional dental prescription.",
        },
    }
    brain_visit = {**submission, "visit": {"visit_date": "2026-02-14"}}
    brain_response = client.post(f"{brain}/cases", headers=headers, json=brain_visit)
    assert brain_response.status_code == 201
    brain_record = brain_response.json()
    result = client.post(f"{dental}/cases", headers=headers, json=submission)
    assert result.status_code == 201
    record = result.json()
    assert record["status"] == "draft"
    assert client.post(f"{dental}/cases", headers=headers, json=submission).json() == record
    history_path = "/api/v1/demo/cases/history"
    history = client.get(history_path, params={"specialty": "dental"}, headers=headers).json()
    assert [(entry["id"], entry["patient_name"]) for entry in history] == [
        (record["id"], "Noor Example")
    ]
    assert [
        entry["id"]
        for entry in client.get(
            history_path, params={"specialty": "brain_mri"}, headers=headers
        ).json()
    ] == [brain_record["id"]]
    assert {
        entry["id"]
        for entry in client.get(
            options_path, params={"specialty": "brain_mri"}, headers=headers
        ).json()["patients"]
    } == {patient["id"], brain_patient["id"]}
    assert client.get(history_path, headers=headers).json() == []

    detail_path = f"/api/v1/cases/{record['id']}"
    assert (
        client.get(detail_path, params={"specialty": "brain_mri"}, headers=headers).status_code
        == 404
    )
    detail = client.get(detail_path, params={"specialty": "dental"}, headers=headers).json()
    assert detail["patient"]["display_name"] == "Noor Example"
    assert detail["metadata"]["visit"] == submission["visit"]
    assert detail["images"] == detail["predictions"] == []

    with factory.begin() as session:
        other = Organization(name="Other synthetic clinic", slug="other-specialty-clinic")
        session.add(other)
        session.flush()
        other_staff = User(
            org_id=other.id,
            email="other-specialty@demo.dermaguard.local",
            password_hash=hash_password(_STAFF_PASSWORD),
            role="staff",
            is_active=True,
        )
        other_patient = Patient(
            org_id=other.id,
            display_label="SYN-OTHER-DENTAL",
            display_name="Other Fictional Patient",
            module_code="dental",
        )
        session.add_all([other_staff, other_patient])
        session.flush()
        other_case = Case(
            org_id=other.id,
            patient_id=other_patient.id,
            created_by=other_staff.id,
            module_code="dental",
            status="draft",
        )
        session.add(other_case)
        session.flush()
        other_patient_id, other_case_id = str(other_patient.id), str(other_case.id)
    denied = client.post(
        f"{dental}/cases",
        headers=headers,
        json={**submission, "patient_id": other_patient_id},
    )
    assert denied.status_code == 404
    assert (
        client.get(
            f"/api/v1/cases/{other_case_id}", params={"specialty": "dental"}, headers=headers
        ).status_code
        == 404
    )
    assert (
        client.get(history_path, params={"specialty": "dental"}, headers=headers).json() == history
    )
    assert (
        client.get(options_path, params={"specialty": "dental"}, headers=headers).json() == options
    )
    directory = "/api/v1/demo/patients"
    timeline = f"{directory}/{patient['id']}/timeline"
    assert client.get(directory).status_code == 401
    assert client.post(directory, json=name).status_code == 401
    assert client.get(timeline).status_code == 401
    assert client.get(f"{directory}/invalid/timeline", headers=headers).status_code == 422
    assert (
        client.get(f"{directory}/{other_patient_id}/timeline", headers=headers).status_code == 404
    )
    assert (
        client.post(directory, headers=headers, json={**name, "org_id": str(other.id)}).status_code
        == 422
    )
    global_patient = client.post(directory, headers=headers, json=name)
    assert global_patient.status_code == 201
    assert client.post(directory, headers=headers, json=name).json() == global_patient.json()
    directory_response = client.get(directory, headers=headers)
    assert directory_response.headers["cache-control"] == "private, no-store"
    assert {entry["id"] for entry in directory_response.json()} == {
        patient["id"],
        brain_patient["id"],
        global_patient.json()["id"],
    }
    history_response = client.get(timeline, headers=headers)
    assert history_response.headers["cache-control"] == "private, no-store"
    assert history_response.json()["patient"] == patient
    assert [item["id"] for item in history_response.json()["visits"]] == [
        brain_record["id"],
        record["id"],
    ]
    assert history_response.json()["visits"][1]["visit"] == submission["visit"]
    assert history_response.json()["visits"][0]["visit"] == {
        "visit_date": "2026-02-14",
        "examining_doctor": None,
        "summary": None,
        "prescription": None,
    }
    assert (
        client.get(f"{directory}/{brain_patient['id']}/timeline", headers=headers).json()["visits"]
        == []
    )


def test_specialty_visibility_is_clinic_scoped_and_admin_only(tmp_path: Path) -> None:
    client, settings, factory = _make_client(tmp_path / "visibility.db")
    staff = {
        "Authorization": f"Bearer {_login(client, settings.demo_staff_email, _STAFF_PASSWORD)}"
    }
    clinician_token = _login(client, settings.demo_clinician_email, _CLINICIAN_PASSWORD)
    clinician = {"Authorization": f"Bearer {clinician_token}"}
    other_email = "other-admin@demo.dermaguard.local"
    with factory.begin() as session:
        organization = session.query(Organization).filter_by(slug=settings.demo_org_slug).one()
        admin = (
            session.query(User)
            .filter_by(org_id=organization.id, email=settings.demo_staff_email)
            .one()
        )
        session.add(ClinicReviewAdmin(org_id=organization.id, user_id=admin.id))
        other = Organization(name="Other specialty clinic", slug="other-visibility-clinic")
        session.add(other)
        session.flush()
        other_admin = User(
            org_id=other.id,
            email=other_email,
            password_hash=hash_password(_STAFF_PASSWORD),
            role="staff",
            is_active=True,
        )
        session.add(other_admin)
        session.flush()
        session.add(ClinicReviewAdmin(org_id=other.id, user_id=other_admin.id))
    other_app = create_app(settings.model_copy(update={"demo_org_slug": other.slug}))
    other_app.dependency_overrides[get_session] = client.app.dependency_overrides[get_session]
    other_token = _login(TestClient(other_app), other_email, _STAFF_PASSWORD)
    other_headers = {"Authorization": f"Bearer {other_token}"}
    path = "/api/v1/demo/specialty-visibility"
    body = {"hidden_specialties": ["skin", "brain_mri"]}
    assert client.get(path).status_code == 401
    assert client.put(path, json=body).status_code == 401
    assert client.put(path, headers=clinician, json=body).status_code == 403
    assert client.get(path, headers=clinician).json() == {"hidden_specialties": []}
    assert (
        client.put(path, headers=staff, json={"hidden_specialties": ["unknown"]}).status_code == 422
    )
    assert (
        client.put(path, headers=staff, json={"hidden_specialties": ["skin", "skin"]}).status_code
        == 422
    )
    assert (
        client.put(path, headers=staff, json={**body, "org_id": str(other.id)}).status_code == 422
    )
    assert client.put(path, headers=staff, json=body).json() == body
    assert client.get(path, headers=clinician).json() == body
    assert client.get(path, headers=other_headers).json() == {"hidden_specialties": []}
    assert (
        client.put(path, headers=other_headers, json={"hidden_specialties": ["chest"]}).status_code
        == 200
    )
    assert client.get(path, headers=staff).json() == body
    assert client.put(path, headers=staff, json={"hidden_specialties": []}).status_code == 200
    with factory() as session:
        events = session.scalars(
            select(ClinicVisibilityChange)
            .where(ClinicVisibilityChange.org_id == organization.id)
            .order_by(ClinicVisibilityChange.created_at)
        ).all()
        assert [event.hidden_specialties for event in events] == [body["hidden_specialties"], []]
        assert all(event.actor_id == admin.id for event in events)
