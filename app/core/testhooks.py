# trace: NFR-OM-06
"""Test-only states required by NFR-OM-06.

(1) a fixed current time, (2) payment mock delay / connection failure /
    malformed responses and
(3) a storage failure injected in the middle of order confirmation. They
    are honoured only when
MC_TEST_HOOKS_ENABLED is true and MC_ENVIRONMENT is not production
(settings refuses that combination), so production can never enter these
states.
"""
from __future__ import annotations

from datetime import datetime

from django.conf import settings

CLOCK = "clock"
PAYMENT_MOCK = "payment_mock"
FAILURE = "failure"

PAYMENT_MODES = (
    "normal",
    "unreachable",
    "invalid_result",
    "missing_result",
    "missing_reference",
    "malformed_reference",
    "missing_processed_at",
    "missing_decline_reason",
)


def enabled() -> bool:
    return (
        bool(getattr(settings, "MC_TEST_HOOKS_ENABLED", False))
        and settings.MC_ENVIRONMENT != "production"
    )


def _get(key: str):
    if not enabled():
        return None
    from core.models import TestHookState

    row = TestHookState.objects.filter(key=key).first()
    return row.value if row else None


def set_state(key: str, value: dict) -> None:
    if not enabled():
        raise RuntimeError("test hooks are disabled")
    from core.models import TestHookState

    TestHookState.objects.update_or_create(key=key, defaults={"value": value})


def clear_state(key: str | None = None) -> None:
    if not enabled():
        raise RuntimeError("test hooks are disabled")
    from core.models import TestHookState

    rows = TestHookState.objects.all()
    if key:
        rows = rows.filter(key=key)
    rows.delete()


def get_state(key: str):
    return _get(key)


def fixed_now() -> datetime | None:
    value = _get(CLOCK)
    if not value or not value.get("fixed"):
        return None
    from core.clock import parse_datetime_jst

    return parse_datetime_jst(value["fixed"])


def payment_mock_config() -> dict:
    value = _get(PAYMENT_MOCK) or {}
    mode = value.get("mode") or "normal"
    delay = value.get("delay_seconds") or 0
    return {"mode": mode if mode in PAYMENT_MODES else "normal", "delay_seconds": float(delay)}


def order_placement_failure() -> bool:
    value = _get(FAILURE) or {}
    return bool(value.get("order_placement"))
