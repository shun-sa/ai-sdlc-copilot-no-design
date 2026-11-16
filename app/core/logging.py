# trace: NFR-OM-01, NFR-SC-06, NFR-SC-10
"""Application log output.

JSON Lines, one event per line, UTF-8 (NFR-OM-01). Passwords, login state,
e-mail addresses, names, addresses and phone numbers are never written to the
log (NFR-SC-06); they are not collected here at all rather than masked.
"""

import json
import logging
import traceback
from contextvars import ContextVar

request_id_var: ContextVar[str] = ContextVar("request_id", default="")
# Error code of the last AppError raised while handling the current request.
# LOG-01 records 業務エラー時のエラーの種類 from it.
error_code_var: ContextVar[str] = ContextVar("error_code", default="")

_RESERVED = {
    "args",
    "asctime",
    "created",
    "exc_info",
    "exc_text",
    "filename",
    "funcName",
    "levelname",
    "levelno",
    "lineno",
    "module",
    "msecs",
    "message",
    "msg",
    "name",
    "pathname",
    "process",
    "processName",
    "relativeCreated",
    "stack_info",
    "taskName",
    "thread",
    "threadName",
}

_ALLOWED_EXTRA = {
    # LOG-01 / LOG-02 / LOG-03 common
    "log",
    "request_id",
    "method",
    "path",
    "status",
    "user_id",
    "duration_ms",
    "event",
    "error_code",
    # LOG-01 処理名と結果
    "operation",
    "result",
    # LOG-02 例外の種類と発生箇所
    "error_type",
    "error_location",
    # LOG-06 外部連携ログ（注文番号・決済金額・通貨・結果・取引参照番号・所要時間）
    "order_number",
    "amount",
    "currency",
    "transaction_reference",
    "elapsed_ms",
    # LOG-05 ジョブ実行ログ（投入件数・違反内容。項目の値は含めない）
    "counts",
    "violations",
}

# Stack frames kept for 障害調査 (NFR-OM-18) when an exception is logged.
_MAX_FRAMES = 20


# trace: NFR-OM-01, NFR-SC-06
class JsonLinesFormatter(logging.Formatter):
    """Format a log record as one JSON object per line."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_var.get(""),
        }
        for key, value in record.__dict__.items():
            if key in _RESERVED or key.startswith("_"):
                continue
            if key in _ALLOWED_EXTRA:
                payload[key] = value
        if record.exc_info:
            # Only the exception class and the code locations are recorded.
            # Exception message text can quote stored or entered data (for
            # example a database error quoting a row), which would be a path
            # for a forbidden field to reach the log (NFR-SC-06). The frames
            # keep the information needed for 障害調査 (NFR-OM-18), and no
            # internal detail is ever returned to the user (NFR-SC-10).
            payload["exception"] = self.safe_exception(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)

    @staticmethod
    def safe_exception(exc_info) -> dict[str, object]:
        """Exception type chain and stack locations, without any message text."""
        exc_type, exc_value, exc_traceback = exc_info
        types: list[str] = []
        current = exc_value
        seen: set[int] = set()
        while current is not None and id(current) not in seen and len(types) < 5:
            seen.add(id(current))
            klass = type(current)
            types.append(f"{klass.__module__}.{klass.__qualname__}")
            current = current.__cause__ or current.__context__
        if not types and exc_type is not None:
            types.append(f"{exc_type.__module__}.{exc_type.__qualname__}")
        frames = [
            f"{frame.filename}:{frame.lineno} in {frame.name}"
            for frame in traceback.extract_tb(exc_traceback)[-_MAX_FRAMES:]
        ]
        return {"types": types, "frames": frames}
