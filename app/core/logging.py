# trace: NFR-OM-01, NFR-OM-11, NFR-OM-18, NFR-SC-06
"""JSON Lines logging (NFR-OM-01) correlated by request id (NFR-OM-18).

Only identifiers, codes and durations are logged.  Passwords, tokens,
e-mail addresses, names, addresses and phone numbers are never handed to
a logger (NFR-SC-06), and exception messages / tracebacks (which may
contain values) are reduced to the exception type and code location
(LOG-02).
"""
from __future__ import annotations

import contextvars
import json
import logging
import os
from datetime import datetime
from zoneinfo import ZoneInfo

JST = ZoneInfo("Asia/Tokyo")
request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "request_id", default=None
)
user_id_var: contextvars.ContextVar[int | None] = contextvars.ContextVar(
    "user_id", default=None
)
# LOG-01: the error answered for the current request (kind, code).
outcome_var: contextvars.ContextVar[tuple[str, str | None] | None] = (
    contextvars.ContextVar("outcome", default=None)
)

APP_LOGGER = "minicommerce.app"
ACCESS_LOGGER = "minicommerce.access"
ERROR_LOGGER = "minicommerce.error"
PAYMENT_LOGGER = "minicommerce.payment"
JOB_LOGGER = "minicommerce.job"

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# trace: NFR-OM-01, NFR-SC-06
class JsonLinesFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict = {
            "timestamp": datetime.fromtimestamp(record.created, JST).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id_var.get(),
            "user_id": user_id_var.get(),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            payload.update(fields)
        else:
            payload["message"] = record.getMessage()
        if record.exc_info and record.exc_info[0] is not None and "exception_type" not in payload:
            payload["exception_type"] = record.exc_info[0].__name__
        return json.dumps(payload, ensure_ascii=False, default=str)


# trace: NFR-OM-01, NFR-OM-18
def log_event(
    logger_name: str, event: str, level: int = logging.INFO, **fields
) -> None:
    logging.getLogger(logger_name).log(
        level, event, extra={"fields": {"event": event, **fields}}
    )


# trace: NFR-OM-11
def note_outcome(error_kind: str, error_code: str | None = None) -> None:
    """Remember the error answered for the current request.

    The LOG-01 entry written at the end of the process reports it as the
    result (the kind of error).  No values are recorded (NFR-SC-06).
    """
    outcome_var.set((error_kind, error_code))


# trace: NFR-OM-18, NFR-SC-06
def exception_location(exc: BaseException) -> str | None:
    """Innermost frame inside the project (file:line function); values
    are never included.
    """
    location = None
    tb = exc.__traceback__
    while tb is not None:
        filename = tb.tb_frame.f_code.co_filename
        if filename.startswith(_PROJECT_ROOT) and "site-packages" not in filename:
            path = os.path.relpath(filename, _PROJECT_ROOT)
            function = tb.tb_frame.f_code.co_name
            location = f"{path}:{tb.tb_lineno} {function}"
        tb = tb.tb_next
    return location


# trace: NFR-OM-18, NFR-SC-06
def log_system_error(exc: BaseException, error_kind: str = "system_error", **fields) -> None:
    """LOG-02: error kind, exception type and location only."""
    log_event(
        ERROR_LOGGER,
        error_kind,
        logging.ERROR,
        error_kind=error_kind,
        exception_type=type(exc).__name__,
        location=exception_location(exc),
        **fields,
    )
