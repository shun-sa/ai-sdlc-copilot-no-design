# trace: IFR-001, FR-031, NFR-OM-06, NFR-SC-24, NFR-SC-06, NFR-PF-17
"""IFR-001 決済要求: response validation (IF-01-EXC-04), the in-process
mock (approve / decline and the NFR-OM-06 (2) failure modes) and the
single request with the fixed 10-second wait."""

from __future__ import annotations

import logging
import re
import threading
from datetime import datetime

import pytest

from core.clock import JST
from payments import gateway, mock
from payments.gateway import PaymentOutcome, PaymentRequest, request_payment, validate_response

NOW = datetime(2027, 4, 10, 10, 0, 0, tzinfo=JST)
REQUEST = PaymentRequest(
    order_number="PO-00000001", amount=5500, currency="JPY", instruction="approve"
)
RELEASE = threading.Event()


# trace: IFR-001
class BlockingGateway:
    """Answers only after the test releases it (used to exceed the wait
    limit without sleeping).
    """

    def request(self, request, options):
        RELEASE.wait(5)
        return {
            "result": "approved",
            "transaction_reference": "MOCK-ABCDEFGHIJKLMNOP",
            "processed_at": NOW.isoformat(),
        }


# trace: IFR-001
class FailingGateway:
    def request(self, request, options):
        raise OSError("connection refused")


# trace: IFR-001
class GarbageGateway:
    def request(self, request, options):
        return ["not", "a", "dict"]


# trace: IFR-001
class TestValidateResponse:
    def test_valid_approval(self):
        outcome = validate_response(
            {
                "result": "approved",
                "transaction_reference": "MOCK-ABCDEFGH12345678",
                "processed_at": "2027-04-10T10:00:00.700+09:00",
            }
        )
        assert outcome == PaymentOutcome("approved", "MOCK-ABCDEFGH12345678", NOW)

    def test_valid_decline(self):
        outcome = validate_response(
            {
                "result": "declined",
                "decline_reason": "DECLINED",
                "processed_at": "2027-04-10T10:00:00+09:00",
            }
        )
        assert outcome == PaymentOutcome("declined", None, NOW)

    @pytest.mark.parametrize(
        "raw",
        [
            None,
            "approved",
            [],
            {"result": "unknown", "processed_at": "2027-04-10T10:00:00+09:00"},
            {
                "transaction_reference": "MOCK-ABCDEFGH12345678",
                "processed_at": "2027-04-10T10:00:00+09:00",
            },
            {"result": "approved", "processed_at": "2027-04-10T10:00:00+09:00"},
            {
                "result": "approved",
                "transaction_reference": "MOCK-123",
                "processed_at": "2027-04-10T10:00:00+09:00",
            },
            {
                "result": "approved",
                "transaction_reference": "MOCK-ABCDEFGH123456789",
                "processed_at": "2027-04-10T10:00:00+09:00",
            },
            {
                "result": "approved",
                "transaction_reference": "MOCK-ABCDEFGH1234567!",
                "processed_at": "2027-04-10T10:00:00+09:00",
            },
            {
                "result": "approved",
                "transaction_reference": "PAY-ABCDEFGH12345678",
                "processed_at": "2027-04-10T10:00:00+09:00",
            },
            {"result": "approved", "transaction_reference": "MOCK-ABCDEFGH12345678"},
            {
                "result": "approved",
                "transaction_reference": "MOCK-ABCDEFGH12345678",
                "processed_at": "yesterday",
            },
            {"result": "declined", "processed_at": "2027-04-10T10:00:00+09:00"},
            {
                "result": "declined",
                "decline_reason": "",
                "processed_at": "2027-04-10T10:00:00+09:00",
            },
        ],
    )
    def test_malformed_responses(self, raw):
        assert validate_response(raw) is None


# trace: IFR-001, NFR-OM-06
class TestMockGateway:
    def _call(self, instruction="approve", **options):
        return mock.MockPaymentGateway().request(
            PaymentRequest("PO-00000001", 5500, "JPY", instruction), {"now": NOW, **options}
        )

    def test_approve_returns_approved_with_mock_reference(self):
        response = self._call("approve")
        assert response["result"] == "approved"
        assert re.fullmatch(r"MOCK-[A-Za-z0-9]{16}", response["transaction_reference"])
        assert response["processed_at"] == "2027-04-10T10:00:00+09:00"
        assert validate_response(response) is not None

    def test_decline_returns_declined_with_reason(self):
        response = self._call("decline")
        assert response == {
            "result": "declined",
            "decline_reason": "DECLINED",
            "processed_at": "2027-04-10T10:00:00+09:00",
        }

    def test_references_are_not_repeated(self):
        assert self._call()["transaction_reference"] != self._call()["transaction_reference"]

    def test_unreachable_mode_raises(self):
        with pytest.raises(ConnectionError):
            self._call(mode="unreachable")

    @pytest.mark.parametrize(
        "instruction, mode",
        [
            ("approve", "invalid_result"),
            ("approve", "missing_result"),
            ("approve", "missing_reference"),
            ("approve", "malformed_reference"),
            ("approve", "missing_processed_at"),
            ("decline", "missing_decline_reason"),
            ("decline", "missing_processed_at"),
        ],
    )
    def test_malformed_modes_are_detected_by_validation(self, instruction, mode):
        assert validate_response(self._call(instruction, mode=mode)) is None

    def test_delay_waits_the_given_seconds(self, monkeypatch):
        waited = []
        monkeypatch.setattr(mock.time, "sleep", waited.append)
        self._call(delay_seconds=12)
        assert waited == [12.0]


# trace: IFR-001, FR-031, NFR-SC-24, NFR-SC-06, NFR-PF-17
@pytest.mark.django_db
class TestRequestPayment:
    def test_fixed_wait_limit_is_ten_seconds(self, settings):
        from django.conf import settings as real

        assert real.MC_PAYMENT_TIMEOUT_SECONDS == 10
        assert isinstance(gateway.get_gateway(), mock.MockPaymentGateway)

    def test_approved_and_declined(self, monkeypatch):
        monkeypatch.setattr("core.clock.now_precise", lambda: NOW)
        approved = request_payment(REQUEST)
        assert approved.result == "approved" and approved.processed_at == NOW
        declined = request_payment(PaymentRequest("PO-00000001", 5500, "JPY", "decline"))
        assert declined == PaymentOutcome("declined", None, NOW)

    def test_answer_after_the_wait_limit_is_a_timeout_error(self, settings):
        settings.MC_PAYMENT_GATEWAY = "tests.unit.test_payments.BlockingGateway"
        settings.MC_PAYMENT_TIMEOUT_SECONDS = 0.2
        RELEASE.clear()
        try:
            outcome = request_payment(REQUEST)
        finally:
            RELEASE.set()
        assert outcome == PaymentOutcome("error", None, None, "timeout")

    def test_call_failure_is_unreachable_error(self, settings):
        settings.MC_PAYMENT_GATEWAY = "tests.unit.test_payments.FailingGateway"
        assert request_payment(REQUEST) == PaymentOutcome("error", None, None, "unreachable")

    def test_malformed_answer_is_invalid_response_error(self, settings):
        settings.MC_PAYMENT_GATEWAY = "tests.unit.test_payments.GarbageGateway"
        assert request_payment(REQUEST) == PaymentOutcome("error", None, None, "invalid_response")

    def test_exactly_one_request_is_sent(self, settings, monkeypatch):
        calls = []

        class Counting(mock.MockPaymentGateway):
            def request(self, request, options):
                calls.append(request)
                raise ConnectionError("down")

        monkeypatch.setattr(gateway, "get_gateway", Counting)
        request_payment(REQUEST)
        assert calls == [REQUEST]

    def test_hook_delay_is_passed_to_the_mock(self, settings, monkeypatch):
        from core import testhooks

        settings.MC_TEST_HOOKS_ENABLED = True
        testhooks.set_state(testhooks.PAYMENT_MOCK, {"mode": "normal", "delay_seconds": 0.01})
        seen = []
        original = mock.MockPaymentGateway.request

        def spy(self, request, options):
            seen.append(options)
            return original(self, request, options)

        monkeypatch.setattr(mock.MockPaymentGateway, "request", spy)
        assert request_payment(REQUEST).result == "approved"
        assert seen[0]["delay_seconds"] == 0.01 and seen[0]["mode"] == "normal"

    def test_logs_contain_only_order_number_amount_currency_and_result(self, caplog, settings):
        settings.MC_PAYMENT_GATEWAY = "tests.unit.test_payments.FailingGateway"
        with caplog.at_level(logging.INFO):
            request_payment(REQUEST)
        events = {r.fields["event"]: r.fields for r in caplog.records if hasattr(r, "fields")}
        assert set(events["payment_request_sent"]) == {
            "event",
            "order_number",
            "amount",
            "currency",
        }
        assert events["payment_response_received"]["result"] == "error"
        assert events["payment_service_error"]["failure_kind"] == "unreachable"
