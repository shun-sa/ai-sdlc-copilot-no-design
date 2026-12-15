# trace: NFR-OM-06
"""Test-support endpoints for the states of NFR-OM-06 (ENV-01 only).

They answer 404 unless MC_TEST_HOOKS_ENABLED is true in a non-production
environment; settings refuse to start production with the hooks enabled,
so these states cannot be set in production.

* PUT/DELETE /api/test-support/clock
    {"now": "2027-04-10T10:00:00.900+09:00"}
* PUT/DELETE /api/test-support/payment-mock
    {"mode": "normal|unreachable|invalid_result|missing_result|
              missing_reference|malformed_reference|
              missing_processed_at|missing_decline_reason",
     "delay_seconds": 12}
* PUT/DELETE /api/test-support/failures
    {"order_placement": true}
* DELETE /api/test-support/state  (clear every test state)
"""
from __future__ import annotations

from rest_framework.decorators import api_view
from rest_framework.response import Response

from core import clock, testhooks
from core.errors import FieldErrors, NotFound


def _ensure_enabled() -> None:
    if not testhooks.enabled():
        raise NotFound(code="RESOURCE_NOT_FOUND")


def _snapshot() -> dict:
    return {
        "clock": testhooks.get_state(testhooks.CLOCK),
        "payment_mock": testhooks.get_state(testhooks.PAYMENT_MOCK),
        "failure": testhooks.get_state(testhooks.FAILURE),
        "now": clock.now_precise().isoformat(),
    }


def _data(request) -> dict:
    return (
        request.data if hasattr(request.data, "get") and not isinstance(request.data, list) else {}
    )


@api_view(["GET", "PUT", "DELETE"])
def clock_state(request):
    _ensure_enabled()
    if request.method == "PUT":
        text = _data(request).get("now")
        errors = FieldErrors()
        if not isinstance(text, str) or clock.parse_datetime_jst(text) is None:
            errors.add("now", "ISO 8601 の日時で指定してください。")
        errors.raise_if_any()
        testhooks.set_state(testhooks.CLOCK, {"fixed": text})
    elif request.method == "DELETE":
        testhooks.clear_state(testhooks.CLOCK)
    return Response(_snapshot())


@api_view(["GET", "PUT", "DELETE"])
def payment_mock_state(request):
    _ensure_enabled()
    if request.method == "PUT":
        data = _data(request)
        errors = FieldErrors()
        mode = data.get("mode", "normal")
        if mode not in testhooks.PAYMENT_MODES:
            errors.add("mode", "指定できる値：" + "・".join(testhooks.PAYMENT_MODES))
        delay = data.get("delay_seconds", 0)
        if (
            isinstance(delay, bool)
            or not isinstance(delay, (int, float))
            or delay < 0
            or delay > 120
        ):
            errors.add("delay_seconds", "0以上120以下の秒数で指定してください。")
        errors.raise_if_any()
        testhooks.set_state(testhooks.PAYMENT_MOCK, {"mode": mode, "delay_seconds": delay})
    elif request.method == "DELETE":
        testhooks.clear_state(testhooks.PAYMENT_MOCK)
    return Response(_snapshot())


@api_view(["GET", "PUT", "DELETE"])
def failure_state(request):
    _ensure_enabled()
    if request.method == "PUT":
        value = _data(request).get("order_placement")
        errors = FieldErrors()
        if not isinstance(value, bool):
            errors.add("order_placement", "true または false で指定してください。")
        errors.raise_if_any()
        testhooks.set_state(testhooks.FAILURE, {"order_placement": value})
    elif request.method == "DELETE":
        testhooks.clear_state(testhooks.FAILURE)
    return Response(_snapshot())


@api_view(["GET", "DELETE"])
def all_state(request):
    _ensure_enabled()
    if request.method == "DELETE":
        testhooks.clear_state()
    return Response(_snapshot())
