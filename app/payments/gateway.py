# trace: IFR-001, FR-031, NFR-PF-17, NFR-SC-24
"""Payment request / response handling for IFR-001.

* Exactly one request per payment operation, no automatic resend (二重決
  済防止).
* Wait at most 10 seconds (settings.MC_PAYMENT_TIMEOUT_SECONDS, a fixed
  value); a later answer is ignored.
* Responses are validated (IF-01-EXC-04); timeouts, connection failures
  and malformed responses all become "error" (連携エラー).
* The gateway implementation is selected by settings so a real service
  can later replace the mock without touching order / stock / amount /
  state logic (NFR-PF-17). The request carries only order number,
  amount, currency and the mock instruction (no personal data:
  NFR-SC-24).
"""
from __future__ import annotations

import logging
import queue
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime

from django.conf import settings
from django.utils.module_loading import import_string

from core import clock, testhooks
from core.logging import ERROR_LOGGER, PAYMENT_LOGGER, log_event

APPROVED = "approved"
DECLINED = "declined"
ERROR = "error"
CURRENCY_JPY = "JPY"
INSTRUCTION_APPROVE = "approve"
INSTRUCTION_DECLINE = "decline"
REFERENCE_RE = re.compile(r"MOCK-[A-Za-z0-9]{16}")


# trace: IFR-001, NFR-SC-24
@dataclass(frozen=True)
class PaymentRequest:
    order_number: str
    amount: int
    currency: str
    instruction: str


# trace: IFR-001, FR-031
@dataclass(frozen=True)
class PaymentOutcome:
    result: str  # approved / declined / error
    transaction_reference: str | None
    processed_at: datetime | None
    failure_kind: str | None = None  # timeout / unreachable / invalid_response


# trace: IFR-001, NFR-PF-17
def get_gateway():
    return import_string(settings.MC_PAYMENT_GATEWAY)()


# trace: IFR-001
def validate_response(raw) -> PaymentOutcome | None:
    """None when the response is malformed (IF-01-EXC-04)."""
    if not isinstance(raw, dict):
        return None
    result = raw.get("result")
    processed_text = raw.get("processed_at")
    processed_at = (
        clock.parse_datetime_jst(processed_text) if isinstance(processed_text, str) else None
    )
    if result not in (APPROVED, DECLINED) or processed_at is None:
        return None
    if result == APPROVED:
        reference = raw.get("transaction_reference")
        if not isinstance(reference, str) or not REFERENCE_RE.fullmatch(reference):
            return None
        return PaymentOutcome(APPROVED, reference, processed_at.replace(microsecond=0))
    reason = raw.get("decline_reason")
    if not isinstance(reason, str) or reason == "":
        return None
    return PaymentOutcome(DECLINED, None, processed_at.replace(microsecond=0))


# trace: IFR-001, FR-031
def request_payment(request: PaymentRequest) -> PaymentOutcome:
    """Send one payment request and wait up to the fixed 10-second
    limit.
    """
    gateway = get_gateway()
    options = testhooks.payment_mock_config()
    options["now"] = clock.now()  # resolved here so the worker thread never touches the database
    log_event(PAYMENT_LOGGER, "payment_request_sent", order_number=request.order_number,
              amount=request.amount, currency=request.currency)
    started = time.monotonic()
    answers: queue.Queue = queue.Queue(maxsize=1)

    def call():
        try:
            answers.put(("ok", gateway.request(request, options)))
        except Exception as exc:  # noqa: BLE001 - any failure of the call is a connection failure
            answers.put(("failed", type(exc).__name__))

    threading.Thread(target=call, name="payment-request", daemon=True).start()
    try:
        status, payload = answers.get(timeout=settings.MC_PAYMENT_TIMEOUT_SECONDS)
    except queue.Empty:
        outcome = PaymentOutcome(ERROR, None, None, "timeout")
    else:
        if status == "failed":
            outcome = PaymentOutcome(ERROR, None, None, "unreachable")
        else:
            outcome = validate_response(payload) or PaymentOutcome(
                ERROR, None, None, "invalid_response"
            )
    duration_ms = round((time.monotonic() - started) * 1000, 1)
    log_event(PAYMENT_LOGGER, "payment_response_received",
              logging.WARNING if outcome.result == ERROR else logging.INFO,
              order_number=request.order_number, amount=request.amount, currency=request.currency,
              result=outcome.result, transaction_reference=outcome.transaction_reference,
              failure_kind=outcome.failure_kind, duration_ms=duration_ms)
    if outcome.result == ERROR:
        log_event(
            ERROR_LOGGER,
            "payment_service_error",
            logging.ERROR,
            error_kind="payment_service_error",
            failure_kind=outcome.failure_kind,
            order_number=request.order_number,
        )
    return outcome
