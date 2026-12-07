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
from app.ml.base import ModelVersion, PredictionResult
from app.ml.modules.skin.intake import SanitizedSkinImage
from app.models.auth import Organization, User
from app.models.cases import AuditEvent, Case, CaseImage, Patient, Prediction, Review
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

    uploads: list[SanitizedSkinImage] = []

    async def capture(image: SanitizedSkinImage, *, settings: Settings) -> None:
        assert settings.app_env == "test"
        uploads.append(image)

    monkeypatch.setattr(image_service, "put_prepared_image", capture)
    photo = (
        Path(__file__).resolve().parents[2] / "docs/demo/images/synthetic-lesion-example-02.png"
    ).read_bytes()
    submission = {
        "patient_id": patient["id"],
        "submission_id": "ed9c8f78-94ae-4a84-beea-27cc6bde2924",
        "visit": {"visit_date": "2026-01-08", "examining_doctor": " Dr. Example "},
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
    assert upload(submission, b"invalid PNG").status_code == 415
    assert not uploads

    created = upload(submission)
    assert created.status_code == 201
    assert upload(submission).json() == created.json()
    assert upload({**submission, "visit": {"examining_doctor": "Dr. Different"}}).status_code == 409
    assert len(uploads) == 1
    detail = client.get(f"/api/v1/cases/{created.json()['id']}", headers=headers).json()
    assert detail["metadata"]["visit"] == {
        "visit_date": "2026-01-08",
        "examining_doctor": "Dr. Example",
    }
    assert detail["predictions"][0]["status"] == "queued"
    assert detail["images"][0]["sha256"] == uploads[0].sha256

    monkeypatch.setattr(case_service, "demo_photo_max_bytes", lambda: 64)
    assert upload(submission, b"a" * (17 * 1024)).status_code == 413
    assert len(uploads) == 1


def _make_client(
    database_path: Path,
) -> tuple[TestClient, Settings, sessionmaker[Session]]:
    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{database_path.as_posix()}",
        demo_clinician_password=_CLINICIAN_PASSWORD,
        demo_staff_password=_STAFF_PASSWORD,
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


def test_worker_results_are_tenant_scoped_and_review_is_separate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, settings, factory = _make_client(tmp_path / "results.db")
    calls: list[str] = []

    async def capture_upload(image: SanitizedSkinImage, *, settings: Settings) -> None:
        pass

    async def predict(
        module_code: str, *, image: CaseImage, metadata: dict[str, object], settings: Settings
    ) -> PredictionResult:
        calls.append(module_code)
        return PredictionResult(
            probabilities={
                "malignancy.benign": 0.1,
                "malignancy.malignant": 0.9,
                "lesion_type.mel": 0.5,
                "lesion_type.nv": 0.5,
            },
            top3=[{"stage": "lesion_type", "class": "mel", "probability": 0.5}],
            model_versions={
                "malignancy": ModelVersion("binary-demo", "a" * 64),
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
    uploads: list[SanitizedSkinImage] = []

    async def capture_upload(image: SanitizedSkinImage, *, settings: Settings) -> None:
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
    assert set(options.json()["metadata_schema"]["properties"]) == {"age", "sex", "lesion_size_mm"}
    payload = {
        "submission_id": "a5b49570-b74d-4522-9715-ea704ffd5c1e",
        "patient_id": patient["id"],
        "sample_id": "01",
        "metadata": {"age": 37, "sex": "unknown"},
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
    for metadata in ({"age": 121}, {"age": True}, {"symptoms": "synthetic"}):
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

    async def unavailable(image: SanitizedSkinImage, *, settings: Settings) -> None:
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


def test_demo_specialties_scope_named_patients_and_records(tmp_path: Path) -> None:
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
        "visit": {"visit_date": "2026-01-08", "examining_doctor": "Dr. Example"},
    }
    assert client.post(f"{brain}/cases", headers=headers, json=submission).status_code == 404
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
    assert client.get(history_path, params={"specialty": "brain_mri"}, headers=headers).json() == []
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
