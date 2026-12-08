"""RFC 7807 problem responses with safe, non-sensitive details."""

from collections.abc import Mapping

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ProblemDetails(BaseModel):
    """RFC 7807 response fields plus a request correlation identifier."""

    type: str = "about:blank"
    title: str
    status: int
    detail: str
    request_id: str | None = None


_SAFE_DETAILS: dict[int, tuple[str, str]] = {
    400: ("Bad Request", "The request could not be processed."),
    401: ("Unauthorized", "Authentication is required."),
    403: ("Forbidden", "The requested action is not permitted."),
    404: ("Not Found", "The requested resource was not found."),
    405: ("Method Not Allowed", "The request method is not supported."),
    409: ("Conflict", "The request conflicts with the current resource state."),
    413: ("Content Too Large", "The request exceeds the allowed size."),
    415: ("Unsupported Media Type", "The request media type is not supported."),
    422: ("Unprocessable Content", "Request validation failed."),
    429: ("Too Many Requests", "The request rate limit was exceeded."),
    500: ("Internal Server Error", "An unexpected error occurred."),
    503: ("Service Unavailable", "The service is temporarily unavailable."),
}


class ApiProblemError(Exception):
    """A domain error mapped to a safe RFC 7807 response."""

    def __init__(self, status_code: int, *, problem_type: str = "about:blank") -> None:
        self.status_code = status_code
        self.problem_type = problem_type
        super().__init__(status_code)


def problem_response(
    request: Request,
    status_code: int,
    *,
    title: str | None = None,
    detail: str | None = None,
    headers: Mapping[str, str] | None = None,
    problem_type: str = "about:blank",
) -> JSONResponse:
    """Build a problem response without echoing arbitrary exception or input values."""

    default_title, default_detail = _SAFE_DETAILS.get(
        status_code,
        ("Request Failed", "The request could not be completed."),
    )
    request_id = getattr(request.state, "request_id", None)
    problem = ProblemDetails(
        type=problem_type,
        title=title or default_title,
        status=status_code,
        detail=detail or default_detail,
        request_id=request_id,
    )
    response_headers = dict(headers or {})
    if request_id:
        response_headers["X-Request-ID"] = request_id
    return JSONResponse(
        status_code=status_code,
        content=problem.model_dump(exclude_none=True),
        headers=response_headers,
        media_type="application/problem+json",
    )
