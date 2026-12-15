# trace: IFR-001, FR-031, NFR-OM-06, NFR-EN-05
"""Payment service mock (ACT-004 / EXT-01). Runs inside this system and
never opens a network connection.

Authentication (IF-01-SEC-01): the mock is invoked as an in-process
call, so no credential is exchanged. It answers within one second:
"approve" -> approved with a MOCK- reference, "decline" -> declined.
When test hooks are enabled (non-production only) it can be delayed,
made unreachable or made to return each malformed response listed in
IF-01-EXC-04 (NFR-OM-06 (2)).
"""
from __future__ import annotations

import secrets
import string
import time

from core import clock
from payments.gateway import INSTRUCTION_APPROVE, PaymentRequest

_REFERENCE_ALPHABET = string.ascii_uppercase + string.digits


# trace: IFR-001, FR-031, NFR-OM-06, NFR-EN-05
class MockPaymentGateway:
    def request(self, request: PaymentRequest, options: dict) -> dict:
        delay = float(options.get("delay_seconds") or 0)
        if delay > 0:
            time.sleep(delay)
        mode = options.get("mode", "normal")
        if mode == "unreachable":
            raise ConnectionError("payment mock is unreachable")
        processed_at = clock.iso(options.get("now"))
        if request.instruction == INSTRUCTION_APPROVE:
            response = {
                "result": "approved",
                "transaction_reference": "MOCK-"
                + "".join(secrets.choice(_REFERENCE_ALPHABET) for _ in range(16)),
                "processed_at": processed_at,
            }
        else:
            response = {
                "result": "declined",
                "decline_reason": "DECLINED",
                "processed_at": processed_at,
            }
        if mode == "invalid_result":
            response["result"] = "unknown"
        elif mode == "missing_result":
            response.pop("result", None)
        elif mode == "missing_reference":
            response.pop("transaction_reference", None)
        elif mode == "malformed_reference":
            response["transaction_reference"] = "MOCK-123"
        elif mode == "missing_processed_at":
            response.pop("processed_at", None)
        elif mode == "missing_decline_reason":
            response.pop("decline_reason", None)
        return response
