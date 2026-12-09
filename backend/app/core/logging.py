"""Structured JSON logging that avoids request bodies and exception messages."""

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any


class JsonLogFormatter(logging.Formatter):
    """Serialize a small allowlist of log fields as one JSON object per line."""

    def format(self, record: logging.LogRecord) -> str:
        log_data: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        for field in ("request_id", "method", "status_code", "duration_ms", "exception_type"):
            value = getattr(record, field, None)
            if value is not None:
                log_data[field] = value
        return json.dumps(log_data, ensure_ascii=False, separators=(",", ":"))


def _sanitize_uvicorn_exception(record: logging.LogRecord) -> bool:
    # Uvicorn has its own console handler, which can print exceptions re-raised by Starlette.
    if record.exc_info:
        exception_class = record.exc_info[0]
        record.msg = "Server exception (%s)"
        record.args = (exception_class.__name__ if exception_class else "unknown",)
        record.exc_info = None
        record.exc_text = None
        record.stack_info = None
    return True


def configure_logging(level: str) -> None:
    """Configure root logging with a JSON formatter and the requested severity."""

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLogFormatter())
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(level)
    for logger_name in ("boto3", "botocore", "s3transfer", "urllib3"):
        logging.getLogger(logger_name).setLevel(logging.WARNING)
    for logger_name in ("httpx", "httpx2", "uvicorn.access"):
        logging.getLogger(logger_name).disabled = True
    logging.getLogger("uvicorn.error").addFilter(_sanitize_uvicorn_exception)
