# trace: FR-031, NFR-EN-05, NFR-OM-01, NFR-OM-18, NFR-SC-06
"""Mock payment service (EXT-01 / IF-01 決済要求（売上確定）).

The payment service is implemented inside this system as a mock and never
opens a network connection (NFR-EN-05, XCN-02). One call handles exactly one
payment of one order, answers within one second, and the caller waits at most
ten seconds. The request is never retried automatically, which is what
prevents double charging (FR-031, IF-01-CON-01).
"""

import logging
import secrets
import string
import time
from dataclasses import dataclass
from datetime import datetime

from core import constants, errors
from core.services.common import now

_ALPHANUMERIC = string.ascii_uppercase + string.digits

# LOG-06 外部連携ログ / LOG-02 エラーログ. The request identifier is added by
# the formatter from the request context, which is what correlates these
# entries with LOG-01 and LOG-03 of the same request (NFR-OM-18).
logger = logging.getLogger("minicommerce.payment")


# trace: FR-031
@dataclass(frozen=True)
class PaymentRequest:
    """IF-01 request: order number, amount, currency, mock instruction."""

    order_number: str
    amount: int
    currency: str
    instruction: str


# trace: FR-031
@dataclass(frozen=True)
class PaymentResponse:
    """IF-01 response: result, transaction reference, decline reason, time."""

    result: str
    transaction_reference: str | None
    decline_reason: str | None
    processed_at: datetime | None


# trace: FR-031
class PaymentUnavailableError(Exception):
    """Raised when the response times out or is malformed (IF-01-EXC-02/04)."""


# trace: FR-031
def generate_transaction_reference() -> str:
    """D-13-05: ``MOCK-`` followed by 16 alphanumeric characters."""
    body = "".join(
        secrets.choice(_ALPHANUMERIC) for _ in range(constants.PAYMENT_TRANSACTION_RANDOM_LENGTH)
    )
    return f"{constants.PAYMENT_TRANSACTION_PREFIX}{body}"


# trace: FR-031
def _mock_service(request: PaymentRequest) -> PaymentResponse:
    """The mock itself: approve -> approved, decline -> declined."""
    if request.instruction == constants.PaymentInstruction.DECLINE:
        return PaymentResponse(
            result=constants.PaymentResult.DECLINED,
            transaction_reference=None,
            decline_reason=constants.PAYMENT_DECLINE_REASON,
            processed_at=now(),
        )
    return PaymentResponse(
        result=constants.PaymentResult.APPROVED,
        transaction_reference=generate_transaction_reference(),
        decline_reason=None,
        processed_at=now(),
    )


# trace: FR-031
def is_valid_response(response: PaymentResponse) -> bool:
    """IF-01-EXC-04: reject malformed responses."""
    if response is None or response.processed_at is None:
        return False
    if response.result == constants.PaymentResult.APPROVED:
        reference = response.transaction_reference or ""
        if not reference.startswith(constants.PAYMENT_TRANSACTION_PREFIX):
            return False
        body = reference[len(constants.PAYMENT_TRANSACTION_PREFIX) :]
        return (
            len(body) == constants.PAYMENT_TRANSACTION_RANDOM_LENGTH
            and body.isalnum()
            and body.isascii()
        )
    if response.result == constants.PaymentResult.DECLINED:
        return bool(response.decline_reason)
    return False


# trace: FR-031, NFR-OM-01, NFR-OM-18, NFR-SC-06
def _log_sent(request: PaymentRequest) -> None:
    """LOG-06 決済要求の送信時."""
    logger.info(
        "payment request sent",
        extra={
            "log": "LOG-06",
            "event": "payment_request_sent",
            "order_number": request.order_number,
            "amount": request.amount,
            "currency": request.currency,
        },
    )


# trace: FR-031, NFR-OM-01, NFR-OM-18, NFR-SC-06
def _log_received(
    request: PaymentRequest,
    result: str,
    elapsed_ms: int,
    transaction_reference: str | None = None,
) -> None:
    """LOG-06 応答受信時（応答待ち超過・応答不正を含む）.

    Only the fields LOG-06 lists are written: 注文番号・決済金額・通貨・結果・
    取引参照番号（承認時）・所要時間. None of them is a forbidden field; the
    buyer's name, address, e-mail and phone number are not passed here at all
    (NFR-SC-06).
    """
    extra: dict[str, object] = {
        "log": "LOG-06",
        "event": "payment_response_received",
        "order_number": request.order_number,
        "amount": request.amount,
        "currency": request.currency,
        "result": result,
        "elapsed_ms": elapsed_ms,
    }
    if result == constants.PaymentResult.APPROVED and transaction_reference:
        extra["transaction_reference"] = transaction_reference
    if result == constants.PaymentResult.ERROR:
        logger.error("payment response received", extra=extra)
    else:
        logger.info("payment response received", extra=extra)


# trace: FR-031, NFR-OM-01, NFR-SC-06
def _log_interface_error(request: PaymentRequest, reason: str) -> None:
    """LOG-02 外部連携エラーの発生時 (E-031-07).

    ``reason`` is one of this module's own fixed strings; no entered or stored
    value and no exception message text reaches the log (NFR-SC-06).
    """
    logger.error(
        "payment interface error",
        extra={
            "log": "LOG-02",
            "event": "external_interface_error",
            "error_code": errors.PAYMENT_SERVICE_ERROR,
            "error_type": "core.services.payment_gateway.PaymentUnavailableError",
            "error_location": f"core.services.payment_gateway.request_payment:{reason}",
            "order_number": request.order_number,
        },
    )


# trace: FR-031
def request_payment(request: PaymentRequest) -> PaymentResponse:
    """Send one payment request and return the response.

    Raises :class:`PaymentUnavailableError` when the answer takes longer than
    the ten second cap or is malformed; the caller then records a payment
    record with result ``error`` and never retries automatically.
    Both the send and the receive are written to LOG-06 (NFR-OM-11).
    """
    _log_sent(request)
    started = time.monotonic()
    try:
        response = _mock_service(request)
    except Exception as exc:  # pragma: no cover - mock never fails in practice
        _log_received(
            request, constants.PaymentResult.ERROR, int((time.monotonic() - started) * 1000)
        )
        _log_interface_error(request, "call_failed")
        raise PaymentUnavailableError("payment service call failed") from exc
    elapsed = time.monotonic() - started
    elapsed_ms = int(elapsed * 1000)
    if elapsed > constants.PAYMENT_RESPONSE_TIMEOUT_SECONDS:
        _log_received(request, constants.PaymentResult.ERROR, elapsed_ms)
        _log_interface_error(request, "response_timeout")
        raise PaymentUnavailableError("payment service response timed out")
    if not is_valid_response(response):
        _log_received(request, constants.PaymentResult.ERROR, elapsed_ms)
        _log_interface_error(request, "malformed_response")
        raise PaymentUnavailableError("payment service response is malformed")
    _log_received(request, response.result, elapsed_ms, response.transaction_reference)
    return response
