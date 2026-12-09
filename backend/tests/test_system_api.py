"""System endpoint and safe error response behavior."""

import logging
from io import StringIO

import pytest
from app.core.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient
from pydantic import ValidationError


def build_client() -> TestClient:
    """Build an isolated application client with deterministic settings."""

    return TestClient(create_app(Settings()))


def test_invalid_settings_hide_input_values() -> None:
    with pytest.raises(ValidationError) as error:
        Settings(app_env="production", secret_key="synthetic-secret-value")

    assert "SECRET_KEY must be a unique value" in str(error.value)
    assert "synthetic-secret-value" not in str(error.value)


def test_app_debug_does_not_enable_storage_sdk_debug() -> None:
    create_app(Settings(log_level="DEBUG"))
    try:
        assert logging.getLogger("dermaguard.http").isEnabledFor(logging.DEBUG)
        for logger_name in ("boto3", "botocore.endpoint", "s3transfer", "urllib3.connectionpool"):
            assert not logging.getLogger(logger_name).isEnabledFor(logging.DEBUG)
    finally:
        create_app(Settings())


def test_health_and_ready_include_request_id() -> None:
    """System probes succeed and expose a server-generated request ID."""

    client = build_client()

    health_response = client.get("/health")
    ready_response = client.get("/ready")

    assert health_response.status_code == 200
    assert health_response.json() == {"status": "ok"}
    assert health_response.headers["x-request-id"]
    assert ready_response.status_code == 200
    assert ready_response.json() == {"status": "ready"}
    assert ready_response.headers["x-request-id"]


def test_not_found_uses_problem_details() -> None:
    """HTTP errors use RFC 7807 media type and include request correlation."""

    response = build_client().get("/missing-resource")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["title"] == "Not Found"
    assert response.json()["status"] == 404
    assert response.json()["request_id"] == response.headers["x-request-id"]


def test_validation_error_does_not_echo_input() -> None:
    """Validation problem responses do not include potentially sensitive input."""

    app = create_app(Settings())

    @app.get("/validation-check")
    async def validation_check(age: int) -> dict[str, int]:
        return {"age": age}

    response = TestClient(app).get("/validation-check", params={"age": "synthetic-sensitive-value"})

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["detail"] == "Request validation failed."
    assert "synthetic-sensitive-value" not in response.text


def test_unexpected_error_is_sanitized(capsys: pytest.CaptureFixture[str]) -> None:
    """Unhandled errors do not expose exception messages to the caller."""

    app = create_app(Settings())

    @app.get("/unexpected-error")
    async def unexpected_error() -> None:
        raise RuntimeError("synthetic-sensitive-value")

    response = TestClient(app, raise_server_exceptions=False).get("/unexpected-error")

    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["detail"] == "An unexpected error occurred."
    assert "synthetic-sensitive-value" not in response.text
    api_log = capsys.readouterr().out
    assert "unhandled_exception" in api_log
    assert "RuntimeError" in api_log
    assert response.headers["x-request-id"] in api_log
    assert "synthetic-sensitive-value" not in api_log


def test_uvicorn_exception_log_does_not_expose_patient_data() -> None:
    """Exercise the server logger that receives exceptions re-raised by Starlette."""

    app = create_app(Settings())

    @app.get("/unexpected-error")
    async def unexpected_error() -> None:
        raise RuntimeError("fictional-patient-visit-summary") from ValueError(
            "fictional-patient-name"
        )

    log_output = StringIO()
    handler = logging.StreamHandler(log_output)
    server_logger = logging.getLogger("uvicorn.error")
    server_logger.addHandler(handler)
    try:
        try:
            TestClient(app).get("/unexpected-error")
        except RuntimeError:
            server_logger.exception("Exception in ASGI application\n")
        else:
            pytest.fail("Expected the unhandled error to propagate to the server")
        server_logger.error("Synthetic server diagnostic")
    finally:
        server_logger.removeHandler(handler)

    server_log = log_output.getvalue()
    assert "fictional-patient" not in server_log
    assert "Traceback" not in server_log
    assert "RuntimeError" in server_log
    assert "Synthetic server diagnostic" in server_log
