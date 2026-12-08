"""FastAPI application factory and top-level middleware/error handling."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.auth import router as auth_router
from app.api.v1.billing_preview import router as billing_preview_router
from app.api.v1.cases import router as cases_router
from app.api.v1.clinic_team import router as clinic_team_router
from app.api.v1.system import router as system_router
from app.core.config import Settings, get_settings
from app.core.errors import ApiProblemError, problem_response
from app.core.logging import configure_logging
from app.middleware import RequestIdMiddleware

logger = logging.getLogger("dermaguard.api")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create the API with validated settings, safe errors, and system routes."""

    app_settings = settings or get_settings()
    configure_logging(app_settings.log_level)

    application = FastAPI(
        title=app_settings.app_name,
        version="0.1.0",
        description="DermaGuard clinical decision-support platform API.",
        telemetry={
            "tracing": False,
            "metrics": False,
            "logs": False,
            "operation_spans": False,
            "auto_configure": False,
        },
    )
    application.state.settings = app_settings

    application.add_middleware(RequestIdMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-Request-ID"],
    )
    application.include_router(system_router)
    application.include_router(auth_router, prefix="/api/v1/auth")
    application.include_router(cases_router, prefix="/api/v1")
    application.include_router(billing_preview_router, prefix="/api/v1/billing")
    application.include_router(clinic_team_router, prefix="/api/v1/clinic/review-admin")

    @application.exception_handler(RequestValidationError)
    async def request_validation_error_handler(
        request: Request, _exc: RequestValidationError
    ) -> JSONResponse:
        return problem_response(request, 422)

    @application.exception_handler(ApiProblemError)
    async def domain_error_handler(request: Request, exc: ApiProblemError) -> JSONResponse:
        return problem_response(request, exc.status_code, problem_type=exc.problem_type)

    @application.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return problem_response(request, exc.status_code, headers=exc.headers)

    @application.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "unhandled_exception",
            extra={
                "request_id": getattr(request.state, "request_id", None),
                "exception_type": type(exc).__name__,
            },
        )
        return problem_response(request, 500)

    return application


app = create_app()
