# trace: NFR-OM-06
"""ENV-01 test hooks (NFR-OM-06).

The state is kept in a small JSON file so that the running server process and the test process (or the
``manage.py test_hooks`` command) share it. Hooks are consulted only when settings.TEST_HOOKS_ENABLED is true;
settings refuse to enable them in production, so the states (1)-(3) of NFR-OM-06 cannot be set there.

Supported keys:
- ``fixed_now``: ISO 8601 datetime (sub-second allowed) used as the current time by core.clock.
- ``payment_delay_seconds``: seconds the mock payment service waits before answering.
- ``payment_fault``: one of PAYMENT_FAULTS (connection failure or malformed responses, IF-01-EXC-03/04).
- ``fail_order_confirmation``: true to raise a fault in the middle of order confirmation (FR-030 E-030-11).
"""

import json
import os
import threading
from datetime import datetime

from django.conf import settings

PAYMENT_FAULTS = (
    "connection_error",
    "invalid_result",
    "approved_missing_reference",
    "approved_invalid_reference",
    "missing_result",
    "missing_processed_at",
    "declined_missing_reason",
)

ALLOWED_KEYS = ("fixed_now", "payment_delay_seconds", "payment_fault", "fail_order_confirmation")

_lock = threading.Lock()
_cache: dict = {"mtime": None, "path": None, "state": {}}


def enabled() -> bool:
    return bool(getattr(settings, "TEST_HOOKS_ENABLED", False))


def _path() -> str:
    return settings.TEST_HOOKS_FILE


def get_state() -> dict:
    """Return the current hook state ({} when hooks are disabled or nothing is set)."""
    if not enabled():
        return {}
    path = _path()
    try:
        mtime = os.stat(path).st_mtime_ns
    except OSError:
        return {}
    with _lock:
        if _cache["path"] == path and _cache["mtime"] == mtime:
            return dict(_cache["state"])
        try:
            with open(path, encoding="utf-8") as handle:
                state = json.load(handle)
        except (OSError, ValueError):
            state = {}
        if not isinstance(state, dict):
            state = {}
        _cache.update({"mtime": mtime, "path": path, "state": state})
        return dict(state)


def get(key: str, default=None):
    return get_state().get(key, default)


def set_state(**values) -> dict:
    """Merge values into the hook state. ``None`` removes a key. Raises RuntimeError when hooks are disabled."""
    if not enabled():
        raise RuntimeError("Test hooks are disabled (MINICOMMERCE_TEST_HOOKS_ENABLED is not true).")
    unknown = set(values) - set(ALLOWED_KEYS)
    if unknown:
        raise ValueError(f"Unknown test hook keys: {sorted(unknown)}")
    fault = values.get("payment_fault")
    if fault is not None and fault not in PAYMENT_FAULTS:
        raise ValueError(f"payment_fault must be one of {PAYMENT_FAULTS}")
    fixed_now = values.get("fixed_now")
    if fixed_now is not None:
        datetime.fromisoformat(str(fixed_now))  # raises ValueError when not ISO 8601
    state = get_state()
    for key, value in values.items():
        if value is None:
            state.pop(key, None)
        else:
            state[key] = value
    _write(state)
    return state


def clear() -> None:
    if not enabled():
        raise RuntimeError("Test hooks are disabled (MINICOMMERCE_TEST_HOOKS_ENABLED is not true).")
    _write({})


def _write(state: dict) -> None:
    path = _path()
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False)
    os.replace(tmp, path)
    with _lock:
        _cache.update({"mtime": None, "path": None, "state": {}})
