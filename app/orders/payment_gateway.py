# trace: IFR-001, FR-031, NFR-EN-05, NFR-OM-06, NFR-PF-17, NFR-SC-24, DR-013
"""IFR-001 決済要求（売上確定）: payment service link and the in-system mock payment service (EXT-01).

- The link is reached only through ``request_payment``; replacing the mock with a real service later only needs a
  different class in settings.PAYMENT_GATEWAY_CLASS (NFR-PF-17).
- The request carries only the order number, amount, currency and mock instruction (no personal data,
  IF-01-SEC-04 / NFR-SC-24). The mock never opens a network connection (NFR-EN-05).
- The caller waits at most 10 seconds and never retries automatically (IF-01-EXC-02, double payment prevention).
- Responses are validated (IF-01-EXC-04); anything malformed is treated as a link error.
- ENV-01 test hooks can delay the mock, make it unreachable, or return malformed responses (NFR-OM-06 (2)).
"""

import collections
import importlib
import re
import secrets
import string
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from datetime import datetime

from django.conf import settings

from core import clock, codes, jsonlog, testhooks

TRANSACTION_REF_PATTERN = re.compile(r"MOCK-[A-Za-z0-9]{16}")
CURRENCY_JPY = "JPY"

_executor = ThreadPoolExecutor(max_workers=16, thread_name_prefix="payment")


# trace: IFR-001, FR-031
@dataclass(frozen=True)
class PaymentRequest:
    order_number: str
    amount: int
    currency: str
    instruction: str


# trace: IFR-001, FR-031, DR-013
@dataclass(frozen=True)
class PaymentOutcome:
    result: str  # approved / declined / error (CD-05)
    transaction_ref: str | None
    processed_at: datetime | None


# trace: IFR-001, NFR-EN-05, NFR-OM-06
class MockPaymentGateway:
    """In-system mock of the payment service (EXT-01). Answers within 1 second unless delayed by a test hook."""

    received_requests: collections.deque = collections.deque(maxlen=1000)
    _received_lock = threading.Lock()

    def send(self, request: PaymentRequest) -> dict:
        with self._received_lock:
            self.received_requests.append(request)
        state = testhooks.get_state()
        delay = state.get("payment_delay_seconds")
        if delay:
            time.sleep(float(delay))
        fault = state.get("payment_fault")
        if fault == "connection_error":
            raise ConnectionError("mock payment service unreachable")
        processed_at = clock.iso(clock.now())
        if request.instruction == codes.INSTRUCTION_DECLINE or fault == "declined_missing_reason":
            response = {"result": "declined", "decline_reason": "DECLINED", "processed_at": processed_at}
        else:
            alphabet = string.ascii_letters + string.digits
            reference = "MOCK-" + "".join(secrets.choice(alphabet) for _ in range(16))
            response = {"result": "approved", "transaction_ref": reference, "processed_at": processed_at}
        return _apply_fault(response, fault)


# trace: NFR-OM-06
def _apply_fault(response: dict, fault: str | None) -> dict:
    if fault == "invalid_result":
        response["result"] = "pending"
    elif fault == "approved_missing_reference":
        response = {"result": "approved", "processed_at": response["processed_at"]}
    elif fault == "approved_invalid_reference":
        response = {"result": "approved", "transaction_ref": "MOCK-123", "processed_at": response["processed_at"]}
    elif fault == "missing_result":
        response.pop("result", None)
    elif fault == "missing_processed_at":
        response.pop("processed_at", None)
    elif fault == "declined_missing_reason":
        response.pop("decline_reason", None)
    return response


# trace: IFR-001, NFR-PF-17
def get_gateway():
    module_name, _, class_name = settings.PAYMENT_GATEWAY_CLASS.rpartition(".")
    return getattr(importlib.import_module(module_name), class_name)()


# trace: IFR-001, FR-031
def _parse_processed_at(value) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return clock.truncate(clock.to_jst(parsed))


# trace: IFR-001, FR-031
def interpret_response(response) -> PaymentOutcome:
    """FR-031 step 7: a well-formed approval has a MOCK- reference and processing time; a well-formed decline has a
    reason and processing time. Everything else is a link error (IF-01-EXC-04)."""
    if not isinstance(response, dict):
        return PaymentOutcome(codes.PAYMENT_ERROR, None, None)
    result = response.get("result")
    processed_at = _parse_processed_at(response.get("processed_at"))
    if processed_at is None:
        return PaymentOutcome(codes.PAYMENT_ERROR, None, None)
    if result == "approved":
        reference = response.get("transaction_ref")
        if isinstance(reference, str) and TRANSACTION_REF_PATTERN.fullmatch(reference):
            return PaymentOutcome(codes.PAYMENT_APPROVED, reference, processed_at)
        return PaymentOutcome(codes.PAYMENT_ERROR, None, None)
    if result == "declined":
        reason = response.get("decline_reason")
        if isinstance(reason, str) and reason:
            return PaymentOutcome(codes.PAYMENT_DECLINED, None, processed_at)
    return PaymentOutcome(codes.PAYMENT_ERROR, None, None)


# trace: IFR-001, FR-031, NFR-SC-24
def request_payment(order_number: str, amount: int, instruction: str) -> PaymentOutcome:
    """Send one payment request (no automatic resend) and wait at most PAYMENT_RESPONSE_TIMEOUT_SECONDS."""
    request = PaymentRequest(order_number=order_number, amount=amount, currency=CURRENCY_JPY, instruction=instruction)
    jsonlog.external_log(
        "request", order_number=order_number, amount=amount, currency=CURRENCY_JPY, instruction=instruction
    )
    started = time.monotonic()
    gateway = get_gateway()
    future = _executor.submit(gateway.send, request)
    try:
        response = future.result(timeout=settings.PAYMENT_RESPONSE_TIMEOUT_SECONDS)
        outcome = interpret_response(response)
        failure = None if outcome.result != codes.PAYMENT_ERROR else "invalid_response"
    except FutureTimeout:
        outcome, failure = PaymentOutcome(codes.PAYMENT_ERROR, None, None), "timeout"
    except Exception:  # noqa: BLE001 - connection failure of the payment service (IF-01-EXC-03)
        outcome, failure = PaymentOutcome(codes.PAYMENT_ERROR, None, None), "connection_error"
    elapsed_ms = int((time.monotonic() - started) * 1000)
    jsonlog.external_log(
        "response",
        order_number=order_number,
        amount=amount,
        currency=CURRENCY_JPY,
        result=outcome.result,
        transaction_ref=outcome.transaction_ref,
        failure=failure,
        elapsed_ms=elapsed_ms,
    )
    return outcome
