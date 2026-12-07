"""Auth API integration checks using an isolated SQLite database."""

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Annotated
from uuid import UUID

from app.api.dependencies import require_roles
from app.core.config import Settings
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.session import get_session
from app.main import create_app
from app.models.auth import Organization, User
from app.services.auth import AuthenticatedUser
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

_CLINICIAN_PASSWORD = "Clinician!Sample2026"
_STAFF_PASSWORD = "Staff!Sample2026"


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


def _login(client: TestClient, email: str, password: str) -> dict[str, object]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200
    return response.json()


def test_login_me_and_cookie_security(tmp_path: Path) -> None:
    client, settings, _ = _make_client(tmp_path / "login.db")

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": f"  {settings.demo_clinician_email.upper()} ",
            "password": _CLINICIAN_PASSWORD,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["role"] == "clinician"
    assert body["expires_in"] == 900
    assert body["csrf_token"] == client.cookies.get("dg_csrf")
    assert "refresh_token" not in body
    assert client.cookies.get("dg_refresh")
    assert client.cookies.get("dg_csrf")
    cookies = response.headers.get_list("set-cookie")
    assert any(
        "dg_refresh=" in cookie and "HttpOnly" in cookie and "SameSite=strict" in cookie
        for cookie in cookies
    )
    assert any("dg_csrf=" in cookie and "SameSite=strict" in cookie for cookie in cookies)

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == settings.demo_clinician_email


def test_invalid_credentials_are_generic_and_lock_account(tmp_path: Path) -> None:
    client, settings, _ = _make_client(tmp_path / "lockout.db")
    responses = [
        client.post(
            "/api/v1/auth/login",
            json={"email": settings.demo_clinician_email, "password": "wrong-password"},
        )
        for _ in range(5)
    ]
    assert all(response.status_code == 401 for response in responses)
    assert all(response.json()["detail"] == "Authentication is required." for response in responses)
    assert responses[-1].json()["status"] == responses[0].json()["status"]
    assert responses[-1].json()["detail"] == responses[0].json()["detail"]

    correct_password_after_lock = client.post(
        "/api/v1/auth/login",
        json={"email": settings.demo_clinician_email, "password": _CLINICIAN_PASSWORD},
    )
    unknown_user = client.post(
        "/api/v1/auth/login",
        json={"email": "unknown@demo.dermaguard.local", "password": _CLINICIAN_PASSWORD},
    )
    assert correct_password_after_lock.status_code == 401
    assert unknown_user.status_code == 401


def test_rate_limit_is_applied_per_ip(tmp_path: Path) -> None:
    client, settings, _ = _make_client(tmp_path / "rate-limit.db")
    for _ in range(settings.auth_ip_limit):
        response = client.post(
            "/api/v1/auth/login",
            json={"email": "unknown@demo.dermaguard.local", "password": "wrong-password"},
        )
        assert response.status_code == 401

    limited = client.post(
        "/api/v1/auth/login",
        json={"email": "unknown@demo.dermaguard.local", "password": "wrong-password"},
    )
    assert limited.status_code == 429


def test_refresh_rotates_and_replay_revokes_the_session_family(tmp_path: Path) -> None:
    client, _, _ = _make_client(tmp_path / "refresh.db")
    original = _login(client, "clinician@demo.dermaguard.local", _CLINICIAN_PASSWORD)
    old_refresh = client.cookies.get("dg_refresh")
    old_csrf = client.cookies.get("dg_csrf")
    assert old_refresh and old_csrf

    rotated = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": old_csrf})
    assert rotated.status_code == 200
    assert client.cookies.get("dg_refresh") != old_refresh
    assert client.cookies.get("dg_csrf") != old_csrf
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {original['access_token']}"},
        ).status_code
        == 401
    )

    client.cookies.clear()
    client.cookies.set("dg_refresh", old_refresh, path="/api/v1/auth")
    client.cookies.set("dg_csrf", old_csrf, path="/api/v1/auth")
    assert (
        client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": old_csrf}).status_code == 401
    )
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {rotated.json()['access_token']}"},
        ).status_code
        == 401
    )


def test_logout_revokes_access_and_requires_csrf(tmp_path: Path) -> None:
    client, _, _ = _make_client(tmp_path / "logout.db")
    body = _login(client, "clinician@demo.dermaguard.local", _CLINICIAN_PASSWORD)
    csrf = client.cookies.get("dg_csrf")
    assert csrf

    rejected = client.post("/api/v1/auth/logout")
    assert rejected.status_code == 403
    assert client.cookies.get("dg_refresh")

    logged_out = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logged_out.status_code == 204
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {body['access_token']}"},
        ).status_code
        == 401
    )


def test_staff_cannot_access_clinician_route_and_tenant_mismatch_fails(tmp_path: Path) -> None:
    client, settings, factory = _make_client(tmp_path / "roles.db")

    @client.app.get("/test/clinician-only")
    async def clinician_only(
        user: Annotated[AuthenticatedUser, Depends(require_roles("clinician"))],
    ) -> dict[str, str]:
        return {"role": user.role}

    staff = _login(client, settings.demo_staff_email, _STAFF_PASSWORD)
    clinician = _login(client, settings.demo_clinician_email, _CLINICIAN_PASSWORD)
    assert (
        client.get(
            "/test/clinician-only",
            headers={"Authorization": f"Bearer {staff['access_token']}"},
        ).status_code
        == 403
    )
    assert client.get(
        "/test/clinician-only",
        headers={"Authorization": f"Bearer {clinician['access_token']}"},
    ).json() == {"role": "clinician"}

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
    clinician_user = clinician["user"]
    assert isinstance(clinician_user, dict)
    forged_token = create_access_token(
        secret=settings.secret_key,
        user_id=UUID(clinician_user["id"]),
        org_id=other_org.id,
        role="staff",
        session_id=UUID(client.cookies.get("dg_refresh").split(".")[1]),
        expires_minutes=settings.access_token_minutes,
    )
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {forged_token}"},
        ).status_code
        == 401
    )
    assert other_user.org_id == other_org.id
