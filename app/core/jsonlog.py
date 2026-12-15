# trace: NFR-OM-01, NFR-OM-11, NFR-OM-18, NFR-SC-06
"""JSON Lines logging (NFR-OM-01) for the log types LOG-01 (application), LOG-02 (error), LOG-03 (access),
LOG-05 (job) and LOG-06 (external payment link).

Every line carries the request identifier so that all logs of one request can be traced (NFR-OM-18).
Prohibited items (passwords, login state values, e-mail addresses, names, addresses, phone numbers) are never
passed to these helpers; as a second safeguard, keys that look like such items are dropped (NFR-SC-06).
Exception messages are never logged because they may contain input or SQL parameter values (LOG-02).
"""

import functools
import json
import logging
import os
import traceback
from datetime import datetime

from core import request_context
from core.clock import JST

LOGGER_NAME = "minicommerce"

_PROHIBITED_KEY_PARTS = (
    "password",
    "token",
    "authorization",
    "email",
    "mail",
    "name",
    "address",
    "postal",
    "phone",
    "recipient",
    "session",
    "cookie",
)
_ALLOWED_KEYS = {"log_type", "event", "job", "error_type"}


# trace: NFR-SC-06
def _safe_fields(fields: dict) -> dict:
    safe = {}
    for key, value in fields.items():
        lowered = key.lower()
        if key not in _ALLOWED_KEYS and any(part in lowered for part in _PROHIBITED_KEY_PARTS):
            continue
        safe[key] = value
    return safe


# trace: NFR-OM-01, NFR-OM-18, NFR-SC-06
class JsonLinesFormatter(logging.Formatter):
    """One JSON object per line, UTF-8, timestamps in JST."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, JST).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "request_id": getattr(record, "request_id", None) or request_context.request_id(),
            "user_id": getattr(record, "user_id", None) or request_context.user_id(),
            "event": record.getMessage(),
        }
        payload.update(_safe_fields(getattr(record, "fields", {}) or {}))
        return json.dumps(payload, ensure_ascii=False, default=str)


# trace: NFR-OM-01
def _logger() -> logging.Logger:
    return logging.getLogger(LOGGER_NAME)


# trace: NFR-OM-01, NFR-OM-11
def app_log(event: str, result: str, level: int = logging.INFO, **fields) -> None:
    """LOG-01: processing start/end and business/input/auth/permission/not-found outcomes."""
    _logger().log(level, event, extra={"fields": {"log_type": "application", "result": result, **fields}})


# trace: NFR-OM-01, NFR-OM-11, NFR-SC-06
def error_log(error_type: str, exc: BaseException | None = None, **fields) -> None:
    """LOG-02: system errors / payment link errors. Only the exception class and location are recorded."""
    info = {"log_type": "error", "error_type": error_type, **fields}
    if exc is not None:
        info["exception"] = type(exc).__name__
        frames = traceback.extract_tb(exc.__traceback__) if exc.__traceback__ else []
        if frames:
            last = frames[-1]
            info["location"] = f"{os.path.basename(last.filename)}:{last.name}:{last.lineno}"
    _logger().error("error", extra={"fields": info})


# trace: NFR-OM-01, NFR-OM-11, NFR-OM-18
def access_log(method: str, path: str, status: int, duration_ms: int, user_id: int | None) -> None:
    """LOG-03: one line per screen/API request (the path never includes the query string)."""
    if status >= 500:
        level = logging.ERROR
    elif status >= 400:
        level = logging.WARNING
    else:
        level = logging.INFO
    _logger().log(
        level,
        "access",
        extra={
            "user_id": user_id,
            "fields": {
                "log_type": "access",
                "method": method,
                "path": path,
                "status": status,
                "duration_ms": duration_ms,
            },
        },
    )


# trace: NFR-OM-01, NFR-OM-11
def external_log(direction: str, **fields) -> None:
    """LOG-06: payment request / response (order number, amount, currency, result, reference, elapsed time)."""
    _logger().info("payment_service", extra={"fields": {"log_type": "external", "direction": direction, **fields}})


# trace: NFR-OM-01, NFR-OM-11
def job_log(job: str, result: str, **fields) -> None:
    """LOG-05: initial data load results (counts or violations without item values)."""
    _logger().info(job, extra={"fields": {"log_type": "job", "job": job, "result": result, **fields}})


# trace: NFR-OM-01, NFR-OM-11
def logged_operation(operation: str):
    """LOG-01: decorator that writes the start and the successful end of a business operation.
    Error outcomes are written by the API / screen error handlers with the error code."""

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            app_log(operation, "start")
            result = func(*args, **kwargs)
            app_log(operation, "success")
            return result

        return wrapper

    return decorator
